# brew-brain

Brew Brain turns a beer described in plain words into a recipe. Code reads what you ask for, looks up matching styles and ingredients in your own data and builds a Target Profile; a small local model (a fine-tuned Qwen3-8B, run through Ollama) composes a recipe from that profile; code then does the brewing maths and checks the result. It is a prototype, and everything runs locally. Project context for contributors and coding agents is in [CLAUDE.md](CLAUDE.md).

## Run

Needs Python 3.11 or later, Node.js 20.9 or later and [Ollama](https://ollama.com), running. Run everything from the repository root.

1. Install:

   ```sh
   python3 -m venv .venv
   .venv/bin/pip install -e 'backend[test]'
   npm install --prefix frontend
   ollama pull hf.co/CompendiumLabs/bge-base-en-v1.5-gguf
   ```

2. Add your data to `data/` (not included; formats are in CLAUDE.md) and add the recipe model to Ollama as `brewbrain-qwen3-8b` (not included; see CLAUDE.md).

3. Build the database:

   ```sh
   .venv/bin/python -m brewbrain.build
   ```

4. Start the backend and the page in two terminals, then open http://localhost:3000:

   ```sh
   .venv/bin/uvicorn --factory brewbrain.app:create_app
   ```

   ```sh
   npm run dev --prefix frontend
   ```

## Test

```sh
.venv/bin/pytest backend
```
