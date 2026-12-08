# brew-brain

Simple knowledge retrieval project for generating brewing recipes from mixed data sources.

You describe a beer in your own words. Code reads the Targets, retrieves Candidates and builds a Target Profile; a small model composes a recipe from that profile alone; code does the brewing maths and checks the result. Everything runs locally.

This is a prototype. The default model is an untrained stand-in (Llama 3.2 1B), and **most requests end in an "unusable output" error** until a fine-tuned model replaces it.

Terms are defined in [GLOSSARY.md](GLOSSARY.md). The model's input and output are specified in [docs/model-formats.md](docs/model-formats.md).

## Setup

Needs Python 3.11 or later, Node.js 20.9 or later and [Ollama](https://ollama.com). Run all commands from the repository root.

```sh
python3 -m venv .venv
.venv/bin/pip install -e 'backend[test]'
npm install --prefix frontend
ollama pull hf.co/bartowski/Llama-3.2-1B-Instruct-GGUF
ollama pull hf.co/CompendiumLabs/bge-base-en-v1.5-gguf
```

## Data

The data is not included. Supply your own in `data/`.

**`bjcp_2021_styles.json`**: an object with a `styles` list. Each style has `id`, `name`, `aliases`, `vitals`, `overall_impression`, `aroma` and `flavor`. `vitals` is `null` or holds `{"min", "max"}` for any of `og`, `fg`, `ibu`, `srm` and `abv`.

**`flavor_vocabulary.txt`**: flavor words separated by commas or new lines.

**`ingredient_flavors.csv`**: columns `ingredient`, `type` (`malt`, `hop` or `yeast`) and `flavor`. Other columns are ignored. A tag means the flavor is present.

**`jsons/*.json`**: one recipe per file, as BeerXML converted to JSON, under `RECIPES.RECIPE`. All values may be strings, and units are BeerXML's (litres, kilograms, °C, minutes).

| Part | Fields read |
| --- | --- |
| Recipe | `NAME`, `TYPE`, `BATCH_SIZE`, `BOIL_TIME`, `OG`, `IBU`, `NOTES` |
| `STYLE` | `NAME`, `TYPE` |
| `FERMENTABLES.FERMENTABLE` | `NAME`, `TYPE`, `AMOUNT`, `YIELD`, `COLOR` |
| `HOPS.HOP` | `NAME`, `ALPHA`, `AMOUNT`, `USE`, `TIME` |
| `YEASTS.YEAST` | `NAME`, `ATTENUATION` |
| `MASH.MASH_STEPS.MASH_STEP` | `STEP_TEMP`, `STEP_TIME` |

Only all-grain beers are used. Extract, partial-mash, cider and mead recipes are skipped. Ingredient yield, alpha acid and attenuation are taken from these recipes (the median for each name), so only ingredients that appear in them can be used.

### Aliases

Hand-editable files in `aliases/`. Rebuild after changing them.

| File | Columns | Purpose |
| --- | --- | --- |
| `styles.csv` | `name,style` | More names for a style. Repeat a name to point it at several; leave `style` empty to stop a name being matched |
| `ingredients.csv` | `kind,name,flavor_name` | Link a recipe ingredient name to a flavor-table name. Names linked to the same flavor name count as one ingredient |
| `families.csv` | `family,word,kind` | A family such as `wheat`: every ingredient of that kind with the word in its name |

## Run

Build the database, and rebuild it after changing the data or aliases. It prints the most common ingredient names that have no flavor tags, which are the next aliases to add.

```sh
.venv/bin/python -m brewbrain.build
```

Then start the backend and the page in two terminals, and open http://localhost:3000.

```sh
.venv/bin/uvicorn --factory brewbrain.app:create_app
```

```sh
npm run dev --prefix frontend
```

### Export Target Profiles

For training examples: one Brew Request per line in, one JSON object per line out. The model is not run.

```sh
.venv/bin/python -m brewbrain.export requests.txt --out profiles.jsonl
```

### API

`POST /api/brew` takes `{"request": "...", "strict": false}` and returns the Targets, Candidates, Target Profile, Generated Recipe (or an error) and warnings. With `strict` true it also returns a pass or fail against each range of the named styles:

```sh
curl -s localhost:8000/api/brew -H 'content-type: application/json' \
  -d '{"request": "an Irish stout", "strict": true}'
```

`POST /api/profile` takes the same request and stops before the model.

### Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `BREW_MODEL` | `ollama` | Model adapter: `ollama` or `fake` |
| `BREW_MODEL_NAME` | `hf.co/bartowski/Llama-3.2-1B-Instruct-GGUF` | Ollama model that composes recipes. Set this to use a fine-tuned model |
| `BREW_EMBEDDER` | `ollama` | Embedder adapter: `ollama` or `fake`. Rebuild after changing it |
| `BREW_EMBEDDER_NAME` | `hf.co/CompendiumLabs/bge-base-en-v1.5-gguf` | Ollama embedding model. Rebuild after changing it |
| `BREW_OLLAMA_URL` | `http://127.0.0.1:11434` | Ollama server |
| `BREW_DB` | `brewbrain.db` | Database file |
| `BREW_BACKEND_URL` | `http://127.0.0.1:8000` | Where the page sends requests |

## How the figures are calculated

- Batch Size is the volume into the fermenter: 5 US gallons unless you state otherwise.
- 70% brewhouse efficiency unless stated. Sugars count in full.
- 60-minute boil (longer if a hop addition needs it), 1 gallon per hour boil-off, 0.5 gallon left as trub.
- IBU: Tinseth with pre-boil gravity and a 10% pellet bonus, which matches the source recipes. Whirlpool and dry hops count as none.
- FG: from yeast attenuation alone. ABV: (OG − FG) × 131.25.

## Limits

- No fruit, spices, finings or water salts.
- No colour. A colour figure in a request is ignored, and none is calculated; name a style instead ([why](docs/adr/0002-colour-is-not-a-target.md)).
- Requests are read by name matching. "Under 40 IBU" means 40, a range means its middle, and litres are not read.
- "No", "not", "without", "don't want" and the like rule out what follows. Anything that cannot be excluded, such as coriander or gluten, is reported. "Belgian yeast" excludes only yeasts with "Belgian" in their name. A negated style is left out of the candidates but is not stated in the Target Profile.

## Code

The backend stages are separate modules in `backend/brewbrain/`, run in order by `pipeline.py`: `parsing`, `retrieval`, `profile`, `adapters` (model and embedder), `composed` and `calculations`, then `checks`.

## Test

Tests need neither Ollama nor your data.

```sh
.venv/bin/pytest backend
```
