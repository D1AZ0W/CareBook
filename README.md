# CareBook

An offline, single-patient portal for Maya Example. The ten supplied PDFs are synthetic. This demo has no user authentication and is intended for a trusted laptop only.

[One-page project statement](PROJECT_STATEMENT.pdf) · [Recording script](DEMO_SCRIPT.md)

## Prepare once

Use Linux with Bash 5, curl, uv, Python 3.12, Node.js 22.12 or newer, pnpm and Ollama. From the repository root, prepare the dependencies while connected.

```sh
(cd backend && uv sync --frozen)
(cd frontend && pnpm install --frozen-lockfile)
ollama pull qwen2.5:3b
```

If Ollama is not already running, start `ollama serve` in a separate terminal before pulling the model. Keep Ollama bound to its default loopback address. Complete this setup before disconnecting. A fresh checkout may need to download packages even if another copy already runs on the same laptop.

## Run offline

Disconnect from the internet and run `./start.sh` from the repository root. Open [CareBook](http://127.0.0.1:5173/) when Vite is ready. Use the numeric address because the API checks the host and browser origin. Ctrl+C stops both servers started by the script. Ollama runs independently. If Ollama is unavailable, the portal uses local fallback answers.

The launcher requires free ports 8000 and 5173 and never stops an existing server. On first launch the backend reads the ten PDFs from `mayas-documents/` and creates `backend/data/maya.db`. Visit [local health status](http://127.0.0.1:8000/api/v1/health) to check document counts and model availability. The OpenAPI schema is available at `/openapi.json`. Interactive API documentation is disabled to avoid remote assets.

## Demo and checks

The default reference date is 28 December 2026, 43 days before the February visit. Use About demo to simulate a different date. Reset replaces local demo entries, including personal notes and saved questions. It leaves the source PDFs unchanged.

Try asking which Metformin dose is recorded, inspect the conflicting sources, and find the preloaded question in Visit Prep. Add a personal history entry and compare its label with the clinic records. In Visit Prep, review the printable checklist and edit a daughter update before copying it. CareBook does not send messages.

## Verify

```sh
(cd backend && uv run --offline --frozen ruff check . && uv run --offline --frozen ruff format --check . && uv run --offline --frozen pytest -q)
(cd frontend && pnpm typecheck && pnpm build)
```

The test suite uses temporary SQLite databases. Deterministic Python rules calculate trends, flag discrepancies and resolve appointment dates. SQLite FTS5 retrieves document excerpts. Generated explanations can still be incomplete or inaccurate. Check the cited records and leave medical decisions to a clinician.

AI tools including Codex and Gemini assisted with development, debugging and testing.
