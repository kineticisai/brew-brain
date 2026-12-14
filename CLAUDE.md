# Brew Brain

Context for anyone working on this repository, human or coding agent. For how to run it, see [README.md](README.md).

## What it is

You describe a beer in your own words (a Brew Request). Code reads the Targets, retrieves Candidates and builds a Target Profile; a small model composes a recipe from that profile alone; code does the brewing maths and checks the result. Everything runs locally. Terms are defined in [GLOSSARY.md](GLOSSARY.md); the main decisions are in `docs/adr/` (code builds the profile and the model only composes, and colour is not a target).

This is a prototype. The default model is a fine-tuned Qwen3-8B, trained on only 20 examples. In a test of 10 new requests, 8 gave a recipe and about 3 were good. Next steps are to improve the model and compare retrieval methods.

## Layout

- `backend/brewbrain/`: Python backend (FastAPI). The stages are separate modules, run in order by `pipeline.py`: `parsing`, `retrieval`, `profile`, `adapters` (model and embedder), `composed` and `calculations`, then `checks`. `build.py` builds the database; `export.py` writes Target Profiles for training.
- `backend/tests/`: tests and fixtures. They need neither Ollama nor your data.
- `frontend/`: Next.js page that sends requests to the backend through `/api/*`.
- `aliases/`: hand-editable name files (below).
- `data/`: your source data, gitignored (below). `data/finetuning/` holds the training examples and, untracked, the training outputs.
- `docs/`: ADRs, `model-formats.md` (prompt and output format) and `agents/` (issue tracker and triage rules).
- `ISSUES.md`, `TRAINING.md`: local notes on known problems and the training run. `ISSUES.md` is gitignored.

Python 3.11 or later, Node.js 20.9 or later and [Ollama](https://ollama.com). Run all commands from the repository root. Test with `.venv/bin/pytest backend`.

## The fine-tuned model

The recipe model is Qwen3-8B (base), fine-tuned with QLoRA on the examples in `data/finetuning/profiles.jsonl`. Each example is a Target Profile and the recipe JSON for it. The model's whole prompt is the Target Profile followed by a blank line, and it answers with the JSON and then stops ([docs/model-formats.md](docs/model-formats.md)).

**If you have the model file** (`brewbrain-qwen3-8b-f16.gguf`), put it next to a file called `Modelfile` containing:

```text
FROM ./brewbrain-qwen3-8b-f16.gguf
TEMPLATE """{{ .Prompt }}

"""
PARAMETER stop "<|endoftext|>"
```

and create the Ollama model, which also shrinks it to 4-bit (about 5 GB):

```sh
ollama create brewbrain-qwen3-8b -q q4_K_M -f Modelfile
```

The `TEMPLATE` matters: without it, Ollama wraps the prompt in a chat format the model never saw in training. Check what Ollama will send; the answer should be `'ABC\n\n'` and nothing else:

```sh
curl -s localhost:11434/api/generate \
  -d '{"model":"brewbrain-qwen3-8b","prompt":"ABC","_debug_render_only":true}' \
  | python3 -c 'import json,sys; print(repr(json.load(sys.stdin)["_debug_info"]["rendered_template"]))'
```

**To train it again**, the training script (`finetuning/train.py`) is kept out of git. It needs Apple Silicon (it uses MLX; it ran on a 16 GB M1 Pro in about 75 minutes, peaking at 7.5 GB) and writes everything under `data/finetuning/output/`. It downloads `Qwen/Qwen3-8B-Base` from Hugging Face, trains, and saves a merged 16-bit model in `data/finetuning/output/merged/`. Ollama cannot read Qwen3 weights directly, so convert them with [llama.cpp](https://github.com/ggml-org/llama.cpp) and then create the model as above:

```sh
python llama.cpp/convert_hf_to_gguf.py data/finetuning/output/merged \
  --outtype f16 --outfile data/finetuning/output/brewbrain-qwen3-8b-f16.gguf
```

After any change to the Target Profile or output format, rebuild the training data (`python -m brewbrain.export`, then write the recipes) and train again.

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

## Build the database

Run `.venv/bin/python -m brewbrain.build` after changing the data or aliases. It prints the most common ingredient names that have no flavor tags, which are the next aliases to add.

## Export Target Profiles

For training examples: one Brew Request per line in, one JSON object per line out. The model is not run.

```sh
.venv/bin/python -m brewbrain.export requests.txt --out profiles.jsonl
```

## API

`POST /api/brew` takes `{"request": "...", "strict": false}` and returns the Targets, Candidates, Target Profile, Generated Recipe (or an error) and warnings. With `strict` true it also returns a pass or fail against each range of the named styles:

```sh
curl -s localhost:8000/api/brew -H 'content-type: application/json' \
  -d '{"request": "an Irish stout", "strict": true}'
```

`POST /api/profile` takes the same request and stops before the model.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `BREW_MODEL` | `ollama` | Model adapter: `ollama` or `fake` |
| `BREW_MODEL_NAME` | `brewbrain-qwen3-8b` | Ollama model that composes recipes: the fine-tuned model, created as described above |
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

- The model was trained on 20 examples. It follows the output format and uses only ingredients it was offered, but it often misses the strength asked for (the check beneath the recipe reports this), can leave out a defining ingredient, and sometimes returns shares that do not add to 100, which gives "unusable output". There is no retry.

- No fruit, spices, finings or water salts.
- No colour. A colour figure in a request is ignored, and none is calculated; name a style instead ([why](docs/adr/0002-colour-is-not-a-target.md)).
- Requests are read by name matching. "Under 40 IBU" means 40, a range means its middle, and litres are not read.
- "No", "not", "without", "don't want" and the like rule out what follows. Anything that cannot be excluded, such as coriander or gluten, is reported. "Belgian yeast" excludes only yeasts with "Belgian" in their name. A negated style is left out of the candidates but is not stated in the Target Profile.

## Working here

- Issues and specs are local markdown files under `.scratch/`, not GitHub issues.
- Use the terms in `GLOSSARY.md`, and record decisions as ADRs in `docs/adr/`.
- `data/`, databases and model files are not committed, and neither is `finetuning/train.py`.
- After any change to the Target Profile or output format, rebuild the training data and retrain the model.

## Agent skills

### Issue tracker

Issues and specs live as local markdown files under `.scratch/<feature>/`, which is gitignored. Do not post them to GitHub. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default roles, recorded in each issue file's `Status:` line: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
