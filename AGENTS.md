# CareBook — Agent Rules & Skill Playbook

> **Project:** Vectrah Technology Pvt. Ltd. Take-Home Assignment — **CareBook** (*"Your health, made clear"*), an offline, calm, mobile-first patient portal for Maya Example (`SV-0001`).
>
> **Authoritative Spec:** [PLAN.md](PLAN.md) | **Source PDFs (read-only):** `mayas-documents/` (10 synthetic PDFs) | **Brand Assets:** `carebook-logo.png`, `carebook-favicon.png`.

## Non-Negotiable Constraints

1. **100% Offline / Zero CDN:** No external APIs, remote Google Fonts, or CDN assets. Only `127.0.0.1` (`8000` FastAPI, `5173` Vite, `11434` Ollama). Use `@fontsource` and custom SVG charts.
2. **8 GB RAM Target:** SQLite + FTS5 + local Ollama `qwen2.5:3b` (`~1.9 GB`). Keep dependencies lean; use `uv` pinned to Python `3.12` and `pnpm`.
3. **Reference Date:** Anchor all countdowns, recency, and preventive nudges to `REFERENCE_DATE` (`2026-12-28` default, **43 days** to `2027-02-09`). Never use `date.today()` / `new Date()` for clinical timing.
4. **Two-Lane Truth (3 Badges):** Strictly separate immutable **Lane 1a `Medical Record`** (Docs `01–03`, `05–10`), **Lane 1b `General Clinic Leaflet`** (Doc `04` — *"Dr. A. Sample's instructions come first"*), and editable **Lane 2 `My History (You entered)`**.
5. **Deterministic Safety:** Pure Python handles all math, lab trends (including embedded `2026-11-10` labs in Doc `10`), medication states, and all 14 conflict/safety rules. `qwen2.5:3b` is strictly for plain-language explanations, grounded Q&A over fenced excerpts, and drafting the Daughter Update. Never advise doses; defer medical decisions with a 1-tap **"Add to 9 Feb Questions"** action.

---

## How Skills Work in This Repository

- **Precedence:** Project skills in `.agents/skills/` override global skills in `~/.gemini/config/skills/` (and `~/.agents/skills/`).
- **Progressive Disclosure:** Do not load every skill upfront. Read a skill's `SKILL.md` only when working on the matching stack layer or phase.
- **Version Control:** Keep `.agents/skills/` and `skills-lock.json` committed so every contributor and agent sees the same stack guidelines.
- **Current Scope:** Only invoke backend/frontend scaffolding once Phase 1 is approved by the user.

---

## Installed Project Skills (`.agents/skills/`)

| Layer | Skill | When to Read & Apply |
| :--- | :--- | :--- |
| **Domain** | `carebook-patient-safety` | **Always** when editing rules, PDF parsers, schemas, Ollama prompts/SSE, provenance badges, safety UI, or offline checks. |
| **Backend** | `uv` | Managing Python `3.12`, `pyproject.toml`, `uv.lock`, virtualenvs, and running `pytest` / `uvicorn`. |
| **Backend** | `ruff` | Linting and formatting Python code under `backend/`. |
| **Backend** | `fastapi` | App lifespan, routers, Pydantic validation, CORS, dependencies, SSE streaming (`StreamingResponse`), and error handling. |
| **Backend** | `pydantic` | Designing Pydantic v2 request/response models, strict field validation, and structured config. |
| **Backend** | `sqlite-best-practices` | SQLite WAL mode, foreign keys, indexes, parameterized SQL, migrations, and FTS5 (`porter unicode61`) queries. |
| **Backend** | `pdf` | PyMuPDF (`pymupdf`) extraction patterns, table/layout parsing verification across `mayas-documents/`. |
| **Backend** | `pytest-coverage` | Writing focused unit/integration/safety test suites (`test_ingestion`, `test_rules`, `test_api`, `test_ai_safety`). |
| **Frontend** | `vite` | `vite.config.ts`, local `/api` proxy, asset bundling, and lean offline builds. |
| **Frontend** | `tailwind-v4` | CSS-first `@theme` tokens (stone/teal/sage/amber/slate/sand), utility conventions, and `@media print`. |
| **Frontend** | `tanstack-router-best-practices` | Type-safe routes for the 5 tabs + `/documents/$docId`, loaders, and navigation state. |
| **Frontend** | `tanstack-query-best-practices` | Query keys, caching, mutations, optimistic UI, and conflict-list invalidation after `My History` writes. |
| **Frontend** | `tanstack-integration-best-practices` | Coordinating TanStack Router with TanStack Query cleanly (no waterfalls). |
| **Frontend** | `vercel-composition-patterns` | Clean React 19 component composition for provenance cards, Medicine Strip Organizer, and structured forms (avoid boolean-prop sprawl). |
| **Frontend** | `web-design-guidelines` | **Mandatory in Phases 2 & 4:** Read the bundled offline snapshot at `.agents/skills/web-design-guidelines/references/command.md` (never fetch from network) and run a `file:line` compliance pass across all `frontend/src/` routes and components (accessibility, contrast, focus management, semantic markup, form usability). |

---

## Utilizing Existing Global Skills (`~/.gemini/config/skills/` & `~/.agents/skills/`)

### Use These Global Skills During CareBook Work

| Global Skill | How to Use It in CareBook |
| :--- | :--- |
| `anti-ai-slop` | **Mandatory in Phases 2 & 4.** Cut AI-slop tells (violet/neon gradients, sparkle motifs, tracked `ALL-CAPS` eyebrows, raw emoji chrome, uniform drop-shadow card walls, buzzword copy). Enforce plain verb+object labels (`Add to 9 Feb Questions`, `Copy for WhatsApp`, `View original note`), `tabular-nums` for clinical numbers/dates/BP/countdowns, `16–18px` reading copy (`1.5–1.7` leading), adaptive horizontal scroll-snap chip rails on `<= 640px`, and smallest-complete-change code discipline. |
| `design-taste-frontend` | **Mandatory in Phases 2 & 4 (adapted for CareBook offline patient portal).** Apply its plain human voice, one cohesive visual system, equal left/right container edges, real product UI discipline, zero empty grounds across `1440 / 1024 / 768 / 390px`, and quiet hover/press micro-interactions (`2px` pointer-fine lift, step-on-hover/press-on-click). **Explicit offline override:** skip online stock-photo searches (`photos.mjs`), external assets, and tech/gaming WebGL/shader scenes—CareBook stays 100% offline using `carebook-logo.png`, `carebook-favicon.png`, calm typography, and custom SVG charts. |
| `apple-design` | **Mandatory in Phase 2.** Build tactile fluid feel aligned with Apple's 4 human needs (safety/predictability, understanding, achievement, joy): instant pointer-down feedback (`:active { transform: scale(0.97); transition: transform 100ms ease-out; }`), zero artificial input latency, interruptible critically-damped (`bounce: 0`) drawers/sheets (e.g., original doctor's note drawer & `My History` entry sheet), optical typography/tracking/leading, spatial consistency, and full `prefers-reduced-motion` support. |
| `vercel-react-best-practices` | Apply in Phase 2 to keep React rendering fast, avoid fetch waterfalls, and keep the offline bundle lean. |
| `mobile-native` | Apply in Phase 2 for 52-year-old smartphone ergonomics: `100dvh`, no sticky hover/tap flash, `font-size >= 16px` inputs (prevents mobile zoom), safe-area bottom-nav padding, and crisp `touch-action`. |
| `emil-design-eng` | Apply in Phase 2 alongside `apple-design` for subtle, crisp drawer/tab/popover polish and consistent interaction craft. |
| `animate`, `animation-performance`, `remove-animations` | Use only restrained composite-only transitions (`transform`/`opacity`) honoring `prefers-reduced-motion`; strip gratuitous motion from clinical data in Phase 4. |
| `ask-sonner` | Read only if you add toast feedback (e.g., *"Added to 9 Feb Questions"*, *"Copied for WhatsApp"*). |
| `break-ui` | Run in Phase 4 with worst-case inputs: very long medicine names, empty `My History`, 0 conflicts, long doctor questions, extreme BP numbers. |
| `fix-layout-shift` | Run in Phase 4 to prevent CLS when local `@fontsource` fonts load or SSE text streams in. |
| `production-readiness` | Run in Phase 4 applying **only local/offline-relevant items**: loading skeletons, empty states, CLS, parameterized SQL, Ollama HTTP timeouts. Skip Redis, CDN, Brotli, and cloud rollout items. |
| `pentest-audit` | Run in Phase 4 focusing on FTS5 query sanitization, SQLite parameterization, XSS-safe rendering of LLM output/PDF text, and strict `127.0.0.1` binding. |

### Out-of-Scope Skills (Skip for CareBook)

Do **not** install or activate **Django** skills (CareBook's backend is **FastAPI + SQLite FTS5 + Pydantic v2**, not Django), `.NET`/`EF Core` (`dotnet-*`, `optimizing-ef-core-queries`), `write-swift`, `animate-expo`, `omarchy*`, or video/ComfyUI/Higgsfield skills.

---

## Frontend Design & Audit Workflow (4 Core Skills)

Follow this sequence whenever building or reviewing `frontend/` in **Phases 2 & 4**:

1. **Design & Architecture (`anti-ai-slop` + `design-taste-frontend`):** Establish the single cohesive stone/teal/sage/amber system, aligned equal left/right edges, plain patient-centered copy, `tabular-nums`, CareBook brand integration, and adaptive mobile layout—with zero AI-slop chrome and zero online assets/shaders.
2. **Interaction & Tactile Feel (`apple-design` + `mobile-native` + `emil-design-eng`):** Add instant pointer-down press feedback, critically-damped (`bounce: 0`) interruptible drawers/sheets, `100dvh`, `>= 16px` inputs, `48px+` tap targets, and `prefers-reduced-motion` fallbacks.
3. **Accessibility & Interface Audit (`web-design-guidelines`):** Read `.agents/skills/web-design-guidelines/references/command.md` (offline) and audit every route/component in `frontend/src/`, fixing all `file:line` findings (keyboard focus, ARIA semantics, contrast, form labels, print layout).

---

## Phase-by-Phase Skill Playbook

- **Phase 1 — Backend & PDF Ingestion:** `carebook-patient-safety`, `uv`, `ruff`, `fastapi`, `pydantic`, `sqlite-best-practices`, `pdf`, `pytest-coverage`.
- **Phase 2 — Mobile-First Frontend Shell:** `carebook-patient-safety`, `vite`, `tailwind-v4`, `tanstack-router-best-practices`, `tanstack-query-best-practices`, `tanstack-integration-best-practices`, `vercel-composition-patterns`, `web-design-guidelines` + global `anti-ai-slop`, `design-taste-frontend`, `apple-design`, `vercel-react-best-practices`, `mobile-native`, `emil-design-eng`, (`ask-sonner` if used).
- **Phase 3 — Local Ollama (`qwen2.5:3b`) & Safety Guardrails:** `carebook-patient-safety`, `fastapi` (SSE streaming), `pydantic`, `pytest-coverage`.
- **Phase 4 — Offline Stress-Test & Polish:** `carebook-patient-safety`, `web-design-guidelines` + global `anti-ai-slop`, `design-taste-frontend` (viewport audit at `390 / 768 / 1024 / 1440px`), `break-ui`, `fix-layout-shift`, `remove-animations`, `production-readiness`, `pentest-audit`.
