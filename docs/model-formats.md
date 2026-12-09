# Model input and output formats

**Status: approved 2026-12-07**, including the proposals under [Decisions](#decisions). Revised 2026-12-08 to remove colour (see [ADR-0002](adr/0002-colour-is-not-a-target.md)). Changing either format means rebuilding that data (see [ADR-0001](adr/0001-code-builds-target-profile-model-only-composes.md)).

All names and figures in the examples are made up.

## Input: the Target Profile

Plain text, one item per line, in a fixed order. Plain text costs fewer tokens than JSON and keeps the input visibly different from the output.

| Section | Line format | Most lines |
| --- | --- | --- |
| `TARGETS` | `key: value` | one per key |
| `FERMENTABLES` | `name \| flavors` | 10 |
| `HOPS` | `name \| alpha acid % \| flavors` | 10 |
| `YEASTS` | `name \| attenuation % \| flavors` | 4 |
| `RECIPES` | one block per similar Source Recipe | 3 recipes |
| `STYLES` | `name \| ranges \| one-sentence description` | 3 |

Rules:

- Target keys, in order: `style`, `flavors`, `require`, `exclude`, `abv`, `ibu`. A key is left out when the request says nothing about it.
- Batch Size and efficiency are not in the profile. The output is all proportions and amounts per gallon, so only the calculations need them.
- Yield is left out for the same reason.
- No colour is stated anywhere; a style's name implies it. Ingredient names and style descriptions are copied as they are, so they may still mention colour.
- An ingredient with no flavor tags has `-` in that column.
- A section with nothing to list is left out.
- A recipe block uses the output's units (grain percentages, IBU shares, ounces per gallon), so the model sees amounts in the form it must return them.

## Output: the composed recipe

One JSON object and nothing else.

| Field | Type | Meaning |
| --- | --- | --- |
| `og` | number | Target original gravity, such as `1.052` |
| `ibu` | number | Target total bitterness |
| `grains` | list of `{name, percent}` | Share of the grain bill by weight. Sums to 100. Includes any sugars |
| `hops` | list, see below | Every hop addition |
| `yeast` | string | One yeast |
| `mash` | list of `{temp_f, minutes}` | One item per step |
| `fermentation` | list of `{temp_f, days}` | One item per stage |

Each hop addition has `name`, `use` and the fields for that use:

| `use` | Fields | Notes |
| --- | --- | --- |
| `boil` | `minutes`, `ibu_share` | `minutes` is time left in the boil. `ibu_share` is a percentage of `ibu`; the shares of all boil additions sum to 100 |
| `whirlpool` | `minutes`, `oz_per_gal` | Ounces per US gallon of Batch Size |
| `dry_hop` | `days`, `oz_per_gal` | Ounces per US gallon of Batch Size |

Every ingredient `name` is copied exactly from the profile's lists, because the calculations look up its properties by name.

## Example 1: a named style

Brew Request: *"A Cloudbank IPA with mango and pine, no wheat, around 6.5%, use Sunfall hops."*

Input:

```text
TARGETS
style: Cloudbank IPA
flavors: mango, pine
require: Sunfall
exclude: wheat
abv: 6.5

FERMENTABLES
Field Pale | bread, cracker
Soft Oat Flake | creamy
Amber Toast | toast, honey

HOPS
Sunfall | 13.0 | mango, orange
Ridgepine | 11.5 | pine, grapefruit
Quiet Valley | 5.0 | floral

YEASTS
Orchard Ale | 74 | peach, apricot
Plain Ale | 78 | -

RECIPES
1. Cloudbank IPA | OG 1.064 | IBU 40
grains: Field Pale 80, Soft Oat Flake 20
hops: Ridgepine boil 60min 100%; Sunfall whirlpool 20min 0.6; Sunfall dry_hop 4days 0.8
yeast: Orchard Ale
mash: 154F 60min
fermentation: 66F 10days

STYLES
Cloudbank IPA | OG 1.060-1.072 | FG 1.012-1.016 | IBU 30-50 | ABV 6.0-7.5 | A soft, cloudy, juicy beer.
```

Output:

```json
{
  "og": 1.063,
  "ibu": 40,
  "grains": [
    {"name": "Field Pale", "percent": 82},
    {"name": "Soft Oat Flake", "percent": 18}
  ],
  "hops": [
    {"name": "Ridgepine", "use": "boil", "minutes": 60, "ibu_share": 70},
    {"name": "Ridgepine", "use": "boil", "minutes": 10, "ibu_share": 30},
    {"name": "Sunfall", "use": "whirlpool", "minutes": 20, "oz_per_gal": 0.6},
    {"name": "Sunfall", "use": "dry_hop", "days": 4, "oz_per_gal": 0.8},
    {"name": "Ridgepine", "use": "dry_hop", "days": 4, "oz_per_gal": 0.3}
  ],
  "yeast": "Orchard Ale",
  "mash": [{"temp_f": 154, "minutes": 60}],
  "fermentation": [{"temp_f": 66, "days": 10}]
}
```

## Example 2: no named style

Brew Request: *"Something toasty with a bit of honey, not too bitter."*

"Not too bitter" produces no Target: no language model reads the request, and it names no number.

Input:

```text
TARGETS
flavors: toast, honey

FERMENTABLES
Field Pale | bread, cracker
Amber Toast | toast, honey
Deep Kiln | caramel, toffee

HOPS
Quiet Valley | 5.0 | floral
Hedgerow | 6.2 | earthy, honey

YEASTS
Plain Ale | 78 | -
Hearth Ale | 70 | bread, plum

RECIPES
1. Copper Meadow Ale | OG 1.048 | IBU 25
grains: Field Pale 85, Amber Toast 10, Deep Kiln 5
hops: Quiet Valley boil 60min 80%; Quiet Valley boil 10min 20%
yeast: Hearth Ale
mash: 153F 60min
fermentation: 66F 14days

STYLES
Copper Meadow Ale | OG 1.044-1.052 | FG 1.010-1.014 | IBU 20-30 | ABV 4.2-5.2 | An amber beer with toast and honey.
```

Output:

```json
{
  "og": 1.049,
  "ibu": 22,
  "grains": [
    {"name": "Field Pale", "percent": 80},
    {"name": "Amber Toast", "percent": 15},
    {"name": "Deep Kiln", "percent": 5}
  ],
  "hops": [
    {"name": "Hedgerow", "use": "boil", "minutes": 60, "ibu_share": 85},
    {"name": "Hedgerow", "use": "boil", "minutes": 10, "ibu_share": 15}
  ],
  "yeast": "Hearth Ale",
  "mash": [{"temp_f": 153, "minutes": 60}],
  "fermentation": [{"temp_f": 66, "days": 14}]
}
```

## Size

Measured with the stand-in model's tokenizer (Llama 3.2 1B):

| Text | Tokens |
| --- | --- |
| The example profiles above | 230–285 |
| The example outputs above | 185–270 |
| Real profiles, 131 requests against the full database: median | about 800 |
| The same, largest | about 1,050 |
| A profile filled to every limit, with long names | about 1,300 |

Profile plus output fits within 2,048 tokens.

With the fine-tuned model's tokenizer (Qwen3), the 20 training profiles are 730 to 1,020 tokens (median 881), their recipes 165 to 388, and the longest profile plus recipe 1,370. Ten new test requests gave profiles of 808 to 1,224 tokens. The Ollama adapter allows 4,096 tokens of context.

## How it is used

- The profile is sent as the whole prompt, as one user turn with no system prompt. Train on exactly that.
- `python -m brewbrain.export` writes the same text that generation sends.
- The Ollama adapter holds decoding to the output's JSON schema, and runs at temperature 0.
- A recipe block leaves out any line its Source Recipe says nothing about. `fermentation:` is nearly always missing, and gives a temperature only (`fermentation: 66F`), so the model cannot learn fermentation schedules from the profile.
- Each ingredient has one spelling within a profile.
- Output is unusable, with no retry, if it is not the JSON above, names an unknown ingredient, or has grain percentages or boil IBU shares more than 2 away from 100.
- A boil addition longer than 60 minutes lengthens the boil to match.

## Decisions

1. **Whirlpool bitterness.** Whirlpool hops add some real bitterness, but their weight is fixed by `oz_per_gal`. Proposal: count them as 0 IBU, so boil additions supply all of `ibu`. The alternative is to estimate their IBU and have the boil additions supply the rest.
2. **First wort and mash hops.** The Source Recipes use both, and the output has neither. Proposal: show first wort additions as `boil` at the full boil time, and drop mash hops.
3. **Batch Size and efficiency** are left out of the profile (see Input). The spec lists the profile's contents without saying either way.
4. **Sugars** are listed under `grains`, so one set of percentages covers all fermentables.
5. **No recipe name** is returned. Add a `name` field if you want the page to title recipes.
6. **Style descriptions** put one sentence of guideline text in each profile, so exported training data would contain BJCP text. BJCP restricts its use, which matters if you share that data or the model.
