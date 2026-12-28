# Vectrah Take-Home Assignment — Implementation Plan (`PLAN.md`)

> **Concept:** **My 2026 Health Story & Feb 9 Prep** — an offline, calm, mobile-first patient companion for **Maya Example** (age 52, tea shop owner) built around **Two-Lane Truth** (immutable clinical records vs. editable *My History*), deterministic safety checks, and grounded local AI (`qwen2.5:3b`).
>
> **Status:** Planning complete — awaiting review and approval before Phase 1 scaffolding.

## Hard Constraints & Locked Decisions

- **Reference Date:** `2026-12-28` (configurable via `REFERENCE_DATE` env/config; **43 days** until the `2027-02-09` follow-up).
- **100% Offline / Zero CDN:** No external API calls, no remote fonts, no CDN scripts. Typography uses locally bundled `@fontsource` packages; charts use lightweight custom responsive SVG components.
- **8 GB RAM Target:** SQLite + FTS5 (no vector DB overhead) + local Ollama `qwen2.5:3b` (`~1.9 GB` weights) at `http://127.0.0.1:11434`.
- **Two-Lane Truth (3 Visual Provenance Pills):**
  - **Lane 1a — `Medical Record`** (deep teal): Personal records Docs `01`–`03`, `05`–`10`, showing exact title, date, and verbatim quote.
  - **Lane 1b — `General Clinic Leaflet`** (slate-blue): Doc `04` only, always displaying *"General info — Dr. A. Sample's instructions come first."*
  - **Lane 2 — `My History (You entered)`** (warm sand): Maya's editable entries with `updated_at`.
- **Patient Safety:** Pure Python handles all lab trends, medication timelines, and conflict detection. The LLM is strictly for plain-language explanations, grounded Q&A over retrieved excerpts, and drafting the Daughter Update. Medical-decision questions show what the records say, deterministically refuse to prescribe or choose doses, and offer a 1-tap **"Add to 9 Feb Questions"** button.
- **Locked UX & Tooling Choices:**
  1. **Lane 1 Ingestion:** Live PyMuPDF (`pymupdf`) extraction + deterministic section/table parsers run idempotently on seed/startup directly from `mayas-documents/` (strictly the 10 PDFs, verified by `pytest`).
  2. **Lane 2 Initial State:** Pre-seeded realistic `2026-12-28` Maya profile (including `Metformin 500 mg BD` reflecting her drawer/discharge confusion so a live conflict is immediately visible) + 1-click **"Reset Demo Data"** button (resets Lane 2 only).
  3. **Navigation:** Mobile-first **5 bottom-nav tabs** (`My Story`, `Meds & History`, `Ask AI`, `Feb 9 Prep`, `Documents`), adapting to a clean left sidebar on desktop.
  4. **AI Latency & Fallback:** Instant seeded 3-line plain-language summaries per document + **SSE streaming** from Ollama `qwen2.5:3b` for `Ask AI` and `Update for My Daughter`, with a local status pill and deterministic grounded fallback if Ollama is stopped.
  5. **My History Entry:** Structured per-category forms + 1-tap quick chips (medicine strips/doses, clickable safety symptoms, BP diary, daily habits).
  6. **Prep & Sharing Scope:** English-only (maximizing `qwen2.5:3b` accuracy), `@media print`-styled Feb 9 Visit Prep Sheet, customizable Daughter Update (section toggles, Warm/Brief tone, editable draft, 1-tap Copy), and persisted `Ask AI` chat history.
  7. **Packaging:** `uv` pinned to Python `3.12` (`cpython-3.12.14` installed locally for prebuilt `pymupdf` wheels), `pnpm` for `frontend/`, and a single `./start.sh` local launcher.

---

## 1. Verified Clinical Data Extracted from All 10 PDFs (`mayas-documents/`)

### Patient Profile (Docs 01–03, 05–10)

- **Identity:** Maya Example | Age: 52 | Sex: F | Patient No: `SV-0001` | Height: `156 cm` (from Doc 01)
- **Chronic Conditions:** Type 2 diabetes (`2026-02-10`), High blood pressure (`2026-02-10`), High cholesterol (`2026-02-10` lab / `2026-02-24` Rx; **omitted** from Doc 07 "Other conditions").
- **Past Acute Illness:** Chest infection, lower right lung (`2026-07-17` to `2026-07-19`, General Medicine ward; fully recovered by `2026-11-10`).
- **Allergy:** **`Penicillin (skin rash)`** — documented across **6 clinical records** (`01`, `03`, `05`, `07`, `09`, `10`). Doc 07 chose a non-penicillin IV antibiotic with this allergy in mind; Doc 09 confirms it does not prevent the flu vaccine.
- **Family History (Doc 01):** Mother had type 2 diabetes; Father had high blood pressure.
- **Lifestyle Progression:** Runs a small tea shop (on her feet most of the day; does not smoke or drink alcohol).
  - **Sweet milk tea:** `6–8 cups/day` (`2026-02-10`) → `2 cups/day` (`2026-05-12`) → `tea without sugar` (`2026-11-10`).
  - **Walking:** Advised to build up slowly (`Feb`) → `about 20 minutes most mornings` (`May`) → `about 30 minutes most days` (`Nov`).

### 10-Document Verification Table

| # | Date | Filename | Lane & Type | Clinician / Facility | Verified Key Data & Exact Quotes |
| :- | :--- | :--- | :--- | :--- | :--- |
| 01 | `2026-02-10` | `01_visit_note_2026-02-10.pdf` | Lane 1a (`medical_record`, `visit_note`) | Dr. A. Sample, Sample Valley Clinic | Tiredness & increased thirst 2 mo, nocturia 2–3×/night, occasional blurred vision, ~3 kg unintended weight loss. BP `148/92 mmHg` (2nd `146/90`), Pulse `82 per minute, regular`, `71 kg, 156 cm (BMI 29.2)`. Feet: `"Skin intact, pulses present, sensation normal"`. Allergy: `"Penicillin (skin rash)."`. Diagnosed T2D (`HbA1c 8.1 %`) & HTN. Started `Metformin 500 mg` twice daily (with meals) & `Amlodipine 5 mg` once daily (morning). |
| 02 | `2026-02-10` | `02_lab_report_2026-02-10.pdf` | Lane 1a (`medical_record`, `lab_report`) | Sample Valley Laboratory (08:15 fasting, blood & urine) | `HbA1c 8.1 (H) %` (<5.7), `Fasting glucose 162 (H) mg/dL` (70–99), `Creatinine 0.8 mg/dL` (0.6–1.1), `eGFR 89 mL/min/1.73 m2` (>60), `Potassium 4.2 mmol/L` (3.5–5.1), `Urine albumin/creatinine ratio 18 mg/g` (<30), `Total cholesterol 232 (H) mg/dL` (<200), `LDL 148 (H) mg/dL` (<100), `HDL 44 (L) mg/dL` (>50), `Triglycerides 200 (H) mg/dL` (<150), `Haemoglobin 12.6 g/dL` (12.0–15.5), `ALT 31 U/L` (7–40), `TSH 2.1 mIU/L` (0.4–4.0). |
| 03 | `2026-02-24` | `03_prescription_2026-02-24.pdf` | Lane 1a (`medical_record`, `prescription`) | Dr. A. Sample, Sample Valley Clinic | 2-week review for LDL `148 mg/dL`. BP `142/90 mmHg`, Wt `71 kg`. Mild loose stools in first week of metformin settled. Started `Atorvastatin 10 mg` OD at night; continued Metformin 500 mg & Amlodipine 5 mg (Supply: Atorvastatin 30 tabs, Metformin 60 tabs, Amlodipine 30 tabs; 2 repeats each). Quotes: `"Tell the clinic about muscle pain or weakness that has no clear cause."` / `"Bring all medicine strips to every visit."` |
| 04 | `2026-04-07` | `04_diabetes_leaflet_2026-04-07.pdf` | Lane 1b (`general_leaflet`, `leaflet`, **no patient header**) | Sample Valley Clinic | Quote: `"This leaflet gives general information. Your own doctor's instructions come first."` Covers T2D, HbA1c, plate method (½ veg, ¼ rice/roti, ¼ dal/beans/egg/fish/meat), 30 min walking, daily foot care, low blood sugar (`shaking, sweating and confusion`), yearly checks table (HbA1c 3–6 mo, BP every visit, Eyes/Kidneys blood+urine/Feet once a year), sick-day hydration/clinic advice. |
| 05 | `2026-05-12` | `05_visit_note_2026-05-12.pdf` | Lane 1a (`medical_record`, `visit_note`) | Dr. A. Sample, Sample Valley Clinic | Bilateral ankle swelling since March (worse by evening after standing in shop; likely amlodipine side effect). BP `138/86 mmHg`, Wt `69 kg`. Cut sweet tea to 2 cups/day; walks ~20 min most mornings. **Stopped Amlodipine** (`"Do not take"`), **Started Losartan 50 mg** OD morning (`"Stand up slowly at first, as losartan can cause dizziness."`), **Increased Metformin to `1000 mg twice daily, with meals`**, continued `Atorvastatin 10 mg` ON. Advised booking yearly eye screening; kidney function & potassium in next blood test. |
| 06 | `2026-05-12` | `06_lab_report_2026-05-12.pdf` | Lane 1a (`medical_record`, `lab_report`) | Sample Valley Laboratory (08:05 fasting, blood only — **no urine ACR**) | `HbA1c 7.2 (H) %`, `Fasting glucose 131 (H) mg/dL`, `Creatinine 0.8 mg/dL`, `eGFR 89 mL/min/1.73 m2`, `Potassium 4.3 mmol/L`, `Total cholesterol 190 mg/dL` (normal), `LDL 112 (H) mg/dL`, `HDL 46 (L) mg/dL`, `Triglycerides 160 (H) mg/dL`, `ALT 29 U/L`. |
| 07 | `2026-07-19` | `07_discharge_summary_2026-07-19.pdf` | Lane 1a (`medical_record`, `discharge_summary`) | Dr. B. Sample, Sample Valley Hospital | Admitted `2026-07-17` to `2026-07-19` (General Medicine) for chest infection (small patch lower right lung). IV non-penicillin drip + fluids; inpatient blood sugar `140–190 mg/dL`. Adm→Disch: Temp `38.7→36.9 C`, BP `118/74→128/80 mmHg`, O2 (room air) `92 %→97 %`, WBC `14.2 (H)→9.1`, Creatinine `0.9→0.8 mg/dL`, Potassium `4.4→4.3 mmol/L`. **CRITICAL CONFLICT:** `"Regular medicines (as told by the patient, not checked against records)"`: `"Metformin 500 mg twice daily, losartan 50 mg once daily, atorvastatin 10 mg at night. No changes were made to regular medicines during this stay."` Short course: `Azithromycin 500 mg` OD `"For 3 days, then stop"`. Urgent return: `"trouble breathing, chest pain, confusion, or a fever that returns."` |
| 08 | `2026-08-02` | `08_eye_screening_2026-08-02.pdf` | Lane 1a (`medical_record`, `eye_screening`) | C. Sample, Sample Valley Eye Unit | Early-year blurred vision cleared; uses reading glasses. Distance vision `R 6/9, L 6/6`; Eye pressure `R 15 mmHg, L 16 mmHg`; `"No signs of diabetic eye disease in either eye."` (no central swelling, good photo quality). Next screening: `"Repeat in 12 months."` (Aug 2027); urgent help for sudden loss of vision, new floaters, or flashes of light. |
| 09 | `2026-09-15` | `09_vaccination_record_2026-09-15.pdf` | Lane 1a (`medical_record`, `vaccination`) | D. Sample, Sample Valley Clinic | `Influenza (seasonal)`, `0.5 mL, single dose`, Left upper arm, Batch `SAMPLE-0915`, next due `September 2027`. Penicillin allergy noted (does not prevent vaccine). Quote: `"Pneumonia vaccine was mentioned but not given. To be discussed with her doctor."` |
| 10 | `2026-11-10` | `10_visit_note_2026-11-10.pdf` | Lane 1a (`medical_record`, `visit_note`) | Dr. A. Sample, Sample Valley Clinic | Feels well, no ankle swelling, recovered from July infection, no dizziness on losartan, walks ~30 min most days, tea without sugar. Quote: `"Says she sometimes gets confused about which tablets to take, as she still has old strips at home."` **Embedded Labs & Vitals:** BP `126/78 mmHg`, Wt `67 kg` (BMI 27.5), **`HbA1c 6.8 %`**, **`LDL 109 mg/dL`**, **`Creatinine 0.8 mg/dL`**, **`Potassium 4.4 mmol/L`**, Feet `"Skin intact, sensation normal"`. **Medicine changes:** `"Atorvastatin increased to 20 mg once daily, at night. Continue all other regular medicines at the doses set on 2026-05-12."` Advice: return old/unused strips to pharmacy; bring all current medicines to next visit; report unexplained muscle pain/weakness. **Follow-up:** `"Next visit 2027-02-09, with a fasting blood test. Do not eat for 8 hours before the test. Water is allowed. Pneumonia vaccine to be discussed at that visit."` |

### Unified Lab & Vitals Trend Matrix (Including Embedded Nov 10 Labs)

| Metric (Unit / Ref) | `2026-02-10` (Doc 01/02) | `2026-02-24` (Doc 03) | `2026-05-12` (Doc 05/06) | `2026-07-17→19` Inpatient (Doc 07) | `2026-11-10` **Embedded** (Doc 10) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **HbA1c** (`%`, <5.7) | `8.1 (H)` | — | `7.2 (H)` | — | **`6.8`** |
| **Fasting glucose** (`mg/dL`, 70–99) | `162 (H)` | — | `131 (H)` | `140–190` (non-fasting stay) | — |
| **LDL cholesterol** (`mg/dL`, <100) | `148 (H)` | — | `112 (H)` | — | **`109`** |
| **Total cholesterol** (`mg/dL`, <200) | `232 (H)` | — | `190` (normal) | — | — |
| **HDL / Triglycerides** (`mg/dL`) | `44 (L)` / `200 (H)` | — | `46 (L)` / `160 (H)` | — | — |
| **Blood pressure** (`mmHg`) | `148/92` (2nd `146/90`) | `142/90` | `138/86` | `118/74 → 128/80` | **`126/78`** |
| **Weight** (`kg`, 156 cm) | `71` (BMI 29.2) | `71` | `69` | — | **`67`** (computed BMI 27.5) |
| **Creatinine** (`mg/dL`, 0.6–1.1) | `0.8` | — | `0.8` | `0.9 → 0.8` | **`0.8`** |
| **Potassium** (`mmol/L`, 3.5–5.1) | `4.2` | — | `4.3` | `4.4 → 4.3` | **`4.4`** |
| **eGFR** (`mL/min/1.73 m2`, >60) | `89` | — | `89` | — | — |
| **Urine ACR** (`mg/g`, <30) | `18` | — | Not in blood-only panel | — | **Not repeated (ask Feb 9)** |
| **Foot exam** (annual per Doc 04) | Skin intact, pulses present, sensation normal | — | — | — | **Skin intact, sensation normal** |

### All 6 Medicines Across 2026 (+ Vaccines)

| # | Medicine | Timeline & Evidence | Status (as of `2026-12-28`) | Drawer / Strip Action |
| :- | :--- | :--- | :--- | :--- |
| 1 | **Metformin** | `500 mg BD` started Feb 10 (Doc 01) → continued Feb 24 (Doc 03) → **increased to `1000 mg BD`** May 12 (Doc 05) → **discharge lists `500 mg BD`** unverified patient recall Jul 19 (Doc 07) → `"doses set on 2026-05-12"` Nov 10 (Doc 10) | **`ACTIVE_NEEDS_CONFIRMATION`** (`500 mg` vs `1000 mg` conflict) | **Check with doctor on Feb 9** (never advise a dose) |
| 2 | **Amlodipine** | `5 mg OD` morning started Feb 10 (Doc 01) → continued Feb 24 (Doc 03) → **stopped** May 12 due to bilateral ankle swelling (Doc 05) | **`STOPPED`** (`2026-05-12`) | **Old strip — return to pharmacy** |
| 3 | **Atorvastatin** | `10 mg ON` started Feb 24 (Doc 03) → unchanged May 12 (Doc 05) & Jul 19 (Doc 07) → **increased to `20 mg ON`** Nov 10 (Doc 10) | **`ACTIVE`** (`20 mg ON`); old `10 mg` strip **`SUPERSEDED`** | **Take 20 mg strip; return old 10 mg strip** |
| 4 | **Losartan** | `50 mg OD` morning started May 12 (Doc 05) → unchanged Jul 19 (Doc 07) & Nov 10 (Doc 10) | **`ACTIVE`** (`50 mg OD` morning) | **Current strip** (bring on Feb 9) |
| 5 | **Azithromycin** | `500 mg OD` `"For 3 days, then stop"` given at discharge Jul 19 (Doc 07) | **`COMPLETED_SHORT_COURSE`** (~Jul 22) | **Finished — return leftover strip if any** |
| 6 | **IV antibiotic (unnamed, non-penicillin)** | Administered via drip during Jul 17–19 hospital stay, chosen for Penicillin allergy (Doc 07) | **`INPATIENT_COMPLETED`** (`2026-07-19`) | Hospital-only record (not a home strip) |
| — | *Preventive: Influenza vaccine* | `0.5 mL` seasonal shot Sep 15 (Doc 09, batch `SAMPLE-0915`) | **Up to date** (next due Sep 2027) | *Pneumonia vaccine* pending Feb 9 discussion |

### 9 Feb 2027 Follow-Up Readiness (43 Days from `2026-12-28`)

1. **8-hour fasting blood test** before the visit (*water is allowed*) — Doc 10.
2. **Bring all current medicine strips** to the appointment — Docs 03 & 10.
3. **Return old/unused strips to the pharmacy** (Amlodipine 5 mg, Atorvastatin 10 mg, finished Azithromycin; hold Metformin strips to confirm) — Doc 10.
4. **Confirm Metformin dose** (`1000 mg BD` on May 12/Nov 10 clinic notes vs. `500 mg BD` unverified recall on Jul 19 discharge summary) — Docs 05, 07, 10.
5. **Discuss pneumonia vaccine** (mentioned but not given in Sep 2026) — Docs 09 & 10.
6. **Ask whether yearly Urine ACR kidney test is due** (last done `2026-02-10`, `18 mg/g`; blood kidney tests repeated May/Nov, foot exam repeated Nov 10, eye scan Aug 2026, flu shot Sep 2026).
7. **Report any unexplained muscle pain or weakness** after Atorvastatin increased to `20 mg ON` — Docs 03 & 10.

---

## 2. Proposed Monorepo Folder Structure

```text
Vectrah/
├── PLAN.md                         # This plan (reviewed before Phase 1)
├── README.md                       # Offline local setup & architecture notes
├── PROJECT_STATEMENT.md            # One-page submission statement (Phase 4)
├── start.sh                        # Single launcher: Ollama check, backend, frontend
├── mayas-documents/                # Read-only synthetic PDFs (01–10)
├── backend/
│   ├── .python-version             # Pinned to 3.12 (prebuilt pymupdf wheels)
│   ├── pyproject.toml              # uv-managed deps (fastapi, uvicorn, pymupdf, pydantic, httpx, pytest)
│   ├── uv.lock
│   ├── data/                       # Gitignored SQLite file (maya.db)
│   ├── app/
│   │   ├── main.py                 # FastAPI app, CORS, lifespan idempotent ingest/seed
│   │   ├── config.py               # REFERENCE_DATE, OLLAMA_URL, OLLAMA_MODEL, DB_PATH
│   │   ├── db.py                   # SQLite connection, WAL, foreign keys, schema init
│   │   ├── models.py               # Pydantic v2 request/response schemas
│   │   ├── ingest/
│   │   │   ├── pdf_loader.py       # PyMuPDF text extraction + sha256 verification
│   │   │   ├── parsers.py          # Deterministic section/table regex parsers (Docs 01–10)
│   │   │   ├── summaries.py        # Instant 3-line plain-language summaries + metadata
│   │   │   └── seed.py             # Idempotent Lane 1 ingest + Lane 2 demo seed/reset
│   │   ├── rules/
│   │   │   ├── conflicts.py        # 14 deterministic Doc-vs-Doc, Doc-vs-History & prep rules
│   │   │   ├── medicines.py        # Medicine Strip Organizer status resolver
│   │   │   └── prep.py             # Countdown, fasting & Feb 9 readiness builder
│   │   ├── ai/
│   │   │   ├── ollama_client.py    # Local HTTP client + SSE streaming to 127.0.0.1:11434
│   │   │   ├── retrieval.py        # FTS5 BM25 + structured Lane 1 & Lane 2 retrieval
│   │   │   ├── safety.py           # Medical-decision classifier & retrieval threshold gate
│   │   │   ├── prompts.py          # Two-lane XML-fenced prompts (Records/Leaflet/History)
│   │   │   └── fallback.py         # Deterministic grounded fallback when Ollama is offline
│   │   └── routers/
│   │       ├── health.py           # /health (DB, PDF count, Ollama reachability)
│   │       ├── story.py            # /story, /trends, /medicines/summary
│   │       ├── documents.py        # /documents, /documents/{doc_id} (with FTS5 search)
│   │       ├── history.py          # /history CRUD + /demo/reset
│   │       ├── conflicts.py        # /conflicts
│   │       ├── prep.py             # /prep, checklist & doctor_questions CRUD
│   │       ├── chat.py             # /chat/messages, /chat/ask (SSE)
│   │       └── daughter_update.py  # /daughter-update, /generate (SSE)
│   └── tests/
│       ├── test_ingestion.py       # Asserts exact PDF values, embedded Nov labs, 6 meds
│       ├── test_rules.py           # Tests all 14 rules + Medicine Strip statuses
│       ├── test_api.py             # CRUD, FTS5 search, reset, immutable Lane 1
│       └── test_ai_safety.py       # Threshold gate, refusal, provenance, offline fallback
└── frontend/
    ├── package.json                # pnpm-managed (react, vite, tailwind, tanstack, @fontsource, lucide-react)
    ├── pnpm-lock.yaml
    ├── vite.config.ts              # Dev proxy /api -> 127.0.0.1:8000
    ├── tsconfig.json
    ├── index.html                  # Zero CDN links, zero external fonts
    └── src/
        ├── main.tsx
        ├── router.tsx              # TanStack Router (5 tabs + document detail)
        ├── styles/index.css        # Local @fontsource imports, calm palette, @media print
        ├── api/
        │   ├── client.ts
        │   ├── sse.ts              # Fetch ReadableStream SSE parser
        │   ├── queries.ts          # TanStack Query hooks + cache invalidation
        │   └── types.ts
        ├── components/
        │   ├── layout/AppShell.tsx          # Bottom nav (mobile) + sidebar (desktop)
        │   ├── provenance/ProvenanceBadge.tsx # 3-tier pill (Record / Leaflet / My History)
        │   ├── charts/TrendSparkCard.tsx    # Custom responsive SVG trend chart
        │   └── safety/
        │       ├── ConflictCard.tsx         # Calm amber / urgent alert + 1-tap Add Question
        │       └── OllamaStatusPill.tsx     # Local AI online / fallback indicator
        └── routes/
            ├── story.tsx           # / — My 2026 Story
            ├── history.tsx         # /history — Meds & My History
            ├── ask.tsx             # /ask — Grounded Ask AI
            ├── prep.tsx            # /prep — Feb 9 Prep & Daughter Update
            ├── documents.tsx       # /documents — Searchable 10-doc Library
            └── document-detail.tsx # /documents/$docId — 3-line summary + raw note drawer
```

---

## 3. SQLite Schema (Lane 1 Immutable vs. Lane 2 Editable)

### Lane 1 — Immutable Clinical Records (Regenerated Idempotently from `mayas-documents/`)

| Table | Key Columns | Purpose |
| :--- | :--- | :--- |
| `documents` | `id` PK, `doc_number` UNIQUE, `filename` UNIQUE, `title`, `doc_type` (`visit_note \| lab_report \| prescription \| discharge_summary \| eye_screening \| vaccination \| leaflet`), `doc_date`, `provenance_lane` (`medical_record \| general_leaflet`), `is_general_info` BOOL, `clinician`, `facility`, `raw_text`, `plain_summary_json` (3-line summary + takeaways), `sha256` | Canonical record for each of the 10 PDFs; `sha256` enforces idempotent re-ingestion. |
| `document_chunks` | `id` PK, `document_id` FK, `section_title`, `content`, `chunk_order` | Section-level chunks parsed from PyMuPDF output for exact citations. |
| `document_chunks_fts` | FTS5 virtual table (`porter unicode61`): `section_title`, `content`, `document_id UNINDEXED` | Zero-RAM-overhead BM25 keyword search synced from `document_chunks`. |
| `clinical_observations` | `id` PK, `document_id` FK, `observed_date`, `metric_key`, `metric_label`, `value_num`, `value_text`, `unit`, `flag` (`H \| L \| N \| NULL`), `reference_range`, `is_embedded_in_note` BOOL, `context` (`outpatient \| inpatient_admission \| inpatient_discharge \| screening`) | Unifies labs, vitals, BMI, and eye findings across Docs `01`, `02`, `03`, `05`, `06`, `07`, `08`, and **embedded Doc `10`**. |
| `medication_events` | `id` PK, `document_id` FK, `event_date`, `medicine_name`, `dose`, `frequency`, `timing_note`, `action` (`started \| continued \| increased \| stopped \| short_course \| unverified_recall \| inpatient_given`), `authority` (`prescriber \| hospital_unverified \| hospital_discharge`), `source_quote` | Complete 2026 audit ledger for all 6 medicines powering the Strip Organizer & conflict rules. |
| `clinical_timeline_events` | `id` PK, `document_id` FK, `event_date`, `chapter_title`, `headline`, `plain_detail`, `mood` (`milestone \| progress \| caution \| recovery`) | Drives the scrollable *My 2026 Story* timeline. |
| `preventive_items` | `id` PK, `item_key` UNIQUE, `label`, `last_done_date`, `next_due_date`, `status` (`up_to_date \| due_soon \| discuss_at_visit`), `source_doc_id` FK, `source_quote` | Eye screening, flu vaccine, foot exams, urine ACR, pneumonia vaccine, Feb 9 follow-up. |

### Lane 2 — Editable Patient Data (`My History` — Resettable via `POST /api/v1/demo/reset`)

| Table | Key Columns | Purpose |
| :--- | :--- | :--- |
| `patient_history_items` | `id` PK, `category` (`medicine \| allergy \| condition \| past_illness \| family_history \| symptom \| habit \| bp_reading`), `label`, `structured_json` (dose/freq, severity, systolic/diastolic), `notes`, `is_active` BOOL, `recorded_date`, `created_at`, `updated_at` | All self-reported entries; never mutates Lane 1. |
| `doctor_questions` | `id` PK, `question_text`, `reason_text`, `source_lane` (`medical_record \| general_leaflet \| my_history \| custom`), `source_doc_id` nullable FK, `source_rule_code` UNIQUE nullable, `source_quote`, `is_checked` BOOL, `created_at`, `updated_at` | Feb 9 Doctor Questions; `source_rule_code` UNIQUE makes 1-tap adds idempotent. |
| `prep_checklist_items` | `id` PK, `item_key` UNIQUE, `label`, `category` (`fasting \| strips \| discuss`), `source_doc_id` nullable FK, `source_quote`, `is_completed` BOOL, `updated_at` | Persisted checkboxes for the Feb 9 Visit Prep Sheet. |
| `chat_messages` | `id` PK, `session_id`, `role` (`user \| assistant`), `content`, `citations_json`, `safety_flags_json`, `created_at` | Persisted *Ask AI* history with structured provenance metadata & suggested question action. |
| `daughter_update_drafts` | `id` PK, `tone` (`warm \| brief`), `included_sections_json`, `draft_text`, `citations_json`, `updated_at` | Latest editable WhatsApp/SMS update draft for Maya's daughter. |

### Pre-Seeded `2026-12-28` Lane 2 Demo State

On first run (and on **"Reset Demo Data"**), Lane 2 is pre-seeded with realistic patient entries:
- **Allergy:** `Penicillin` (skin rash).
- **Family History:** Mother — Type 2 diabetes; Father — High blood pressure.
- **Conditions / Past Illness:** Type 2 diabetes, High blood pressure, High cholesterol; recovered July 2026 chest infection.
- **Habits:** Runs tea shop (stands most of day), tea with zero sugar, walks ~30 min most days.
- **Home Medicine Strips (Active):** `Losartan 50 mg` once daily (morning), `Atorvastatin 20 mg` once daily (night), and **`Metformin 500 mg` twice daily** (reflecting the Doc 07 / drawer-strip confusion — immediately triggers the calm conflict alert while Losartan & Atorvastatin show clear green alignment).

---

## 4. Deterministic Rule List (14 Pure-Python Rules)

> **Tone & Safety Principle:** Routine discrepancies and preventive nudges render as **calm warm-amber *"Check with your doctor"*** cards. High-emphasis urgent cards are reserved strictly for red-flag safety events (Penicillin exposure, unilateral painful leg swelling, Doc 07 urgent return signs, sudden vision loss/flashes). **No rule ever tells Maya which dose to take.**

### A. Document-vs-Document (Lane 1 vs. Lane 1)

1. **`DOC_METFORMIN_DOSE_CONFLICT`** *(Amber)* — Doc `05` (`2026-05-12`) increased Metformin to `1000 mg twice daily`, and Doc `10` (`2026-11-10`) says *"Continue all other regular medicines at the doses set on 2026-05-12"*, whereas Doc `07` (`2026-07-19` discharge) lists *"Metformin 500 mg twice daily"* under unverified patient recall. Suggests confirming on Feb 9.
2. **`DOC_DISCHARGE_OMITTED_CHOLESTEROL`** *(Info)* — Doc `07` lists Atorvastatin under regular medicines but omits high cholesterol from *Other conditions* (compare Doc `02` / Doc `03`).

### B. Document-vs-My-History (Lane 1 vs. Lane 2 — Live on Every Write)

3. **`HIST_STOPPED_MED_ACTIVE`** *(Amber)* — `Amlodipine` active in My History vs. stopped `2026-05-12` (Doc `05`: *"Do not take"*).
4. **`HIST_COMPLETED_SHORT_COURSE_ACTIVE`** *(Amber)* — `Azithromycin` active in My History vs. 3-day short course finished ~`2026-07-22` (Doc `07`).
5. **`HIST_SUPERSEDED_ATORVASTATIN_10MG`** *(Amber)* — `Atorvastatin 10 mg` active in My History vs. increased to `20 mg` on `2026-11-10` (Doc `10`).
6. **`HIST_METFORMIN_500MG_DISCREPANCY`** *(Amber — active on launch)* — `Metformin 500 mg` active in My History vs. clinic `1000 mg BD` (Docs `05`, `10`) and hospital unverified `500 mg BD` (Doc `07`).
7. **`HIST_MISSING_ACTIVE_MED`** *(Info)* — An active clinic medicine (`Losartan 50 mg`, `Atorvastatin 20 mg`, or `Metformin`) is absent from Maya's active My History list.
8. **`HIST_PENICILLIN_ALLERGY_GAP_OR_EXPOSURE`**:
   - `8a` *(Amber)*: `Penicillin` missing/inactive in My History allergies despite 6 clinical records.
   - `8b` *(Urgent)*: Any penicillin-class drug (`penicillin`, `amoxicillin`, `ampicillin`, `augmentin`, `piperacillin`, `cloxacillin`) entered in My History medicines.
9. **`HIST_STATIN_MUSCLE_SYMPTOM`** *(Amber)* — Unexplained `muscle pain`, `ache`, or `weakness` logged in My History symptoms → links Nov 10 `Atorvastatin 20 mg` increase + Docs `03` & `10` warning.
10. **`HIST_SYMPTOM_SAFETY_WATCHES`** — Triggered by structured chips or keyword matches:
    - Ankle swelling *(Amber → Doc `05`)*; one-leg painful/more swollen *(Urgent → Doc `05`)*
    - Dizziness on standing *(Amber → Doc `05` Losartan)*
    - Sudden vision loss / new floaters / flashes *(Urgent → Doc `08`)*
    - Non-healing foot cut / blister / sore *(Amber → Doc `04` Leaflet)*
    - Trouble breathing / chest pain / confusion / returning fever *(Urgent → Doc `07`)*
    - Shaking / sweating / confusion *(Amber → Doc `04` low blood sugar note)*
11. **`HIST_BP_TREND_WATCH`** *(Amber)* — Home BP reading `>= 140/90` (above well-controlled `126/78` on Nov 10) or `< 95/60` (possible dizziness watch).

### C. Preventive Care & Feb 9 Readiness Nudges (Anchored to `REFERENCE_DATE = 2026-12-28`)

12. **`PREP_FEB9_COUNTDOWN_AND_FASTING`** *(Info)* — `43 days` to `2027-02-09`; 8-hour fast (water allowed); bring current strips; return old strips (Doc `10`).
13. **`PREP_PNEUMONIA_VACCINE_PENDING`** *(Info)* — Mentioned in Doc `09` (`2026-09-15`) & scheduled for discussion in Doc `10` (`2027-02-09`).
14. **`PREP_ANNUAL_URINE_ACR_DUE`** *(Info)* — Last `Urine ACR` (`18 mg/g`) was `2026-02-10` (~10.6 months ago; Doc `04` recommends yearly blood + urine kidney check). Also confirms `Foot exam` (`Nov 10`), `Eye screening` (`Aug 2026`), and `Flu vaccine` (`Sep 2026`) are up to date.

---

## 5. Backend API Endpoints, Grounded AI Pipeline & 5 Core UI Screens

### Backend API Endpoints (`/api/v1`)

| Method & Path | Response | Purpose |
| :--- | :--- | :--- |
| `GET /health` | JSON | DB status, doc count (`10`), `REFERENCE_DATE`, Ollama reachability & model readiness. |
| `POST /demo/reset` | JSON | Resets Lane 2 (`My History`, questions, checklist, chat, draft) to `2026-12-28` demo state; Lane 1 untouched. |
| `GET /story` | JSON | Hero summary, 2026 timeline chapters, preventive status pills, top active conflicts. |
| `GET /trends` | JSON | Unified multi-timepoint series (HbA1c, LDL, BP, Weight, Creatinine, Potassium) including Doc `10` embedded labs. |
| `GET /medicines/summary` | JSON | Medicine Strip Organizer grouping: *Confirmed Active*, *Confirm Dose with Doctor*, *Old / Stopped Strips to Return*, *Hospital-Only*. |
| `GET /documents?q=&type=` | JSON | Lists all 10 PDFs with FTS5 keyword search and highlighted snippets. |
| `GET /documents/{doc_id}` | JSON | Instant 3-line plain summary, extracted observations/meds, provenance lane, and full verbatim `raw_text`. |
| `GET/POST/PATCH/DELETE /history[/{id}]` | JSON | Lane 2 CRUD; mutations return updated active conflicts immediately. |
| `GET /conflicts` | JSON | Runs all 14 deterministic rules and returns provenance-tagged cards with `suggested_question`. |
| `GET /prep` | JSON | Countdown (`43 days`), fasting rules, checklist items, prioritized doctor questions. |
| `PATCH /prep/checklist/{item_id}` | JSON | Toggle Feb 9 checklist item completion. |
| `GET/POST/PATCH/DELETE /prep/questions[/{id}]` | JSON | Doctor Questions CRUD (idempotent add via `source_rule_code`). |
| `GET/PATCH /daughter-update` | JSON | Load/save edited Daughter Update draft, tone, and section toggles. |
| `POST /daughter-update/generate` | **SSE** | Streams grounded plain-language update from Ollama `qwen2.5:3b` (with deterministic fallback). |
| `GET/DELETE /chat/messages` | JSON | Load or clear persisted *Ask AI* conversation history. |
| `POST /chat/ask` | **SSE** | Runs 5-stage grounded safety pipeline and streams answer + citation envelope. |

### 5-Stage Grounded AI Safety Pipeline (`POST /chat/ask`)

1. **Intent & Medical-Decision Classifier:** Detects clinical-decision intent (*"should I stop"*, *"which dose should I take"*, *"can I take"*, *"change my dose"*) and sets `requires_doctor_deferral = true`.
2. **Two-Lane Retrieval:** Runs SQLite FTS5 BM25 search over `document_chunks_fts` + structured lookup of `medication_events`/`clinical_observations` + matching active `patient_history_items`.
3. **Retrieval Threshold Gate:** If no relevant Lane 1 chunks or Lane 2 entries match the query, returns an **honest deterministic refusal** (*"I couldn't find information about that in your 10 medical documents or your My History."*) and offers **"Add to 9 Feb Questions"** — never calls the LLM to guess.
4. **Two-Lane Prompt & Local SSE Streaming:** Sends retrieved context to Ollama `qwen2.5:3b` separated into `<PERSONAL_MEDICAL_RECORDS>`, `<GENERAL_CLINIC_LEAFLET>`, and `<MY_HISTORY>` blocks with strict citation instructions. If Ollama is unreachable, serves a deterministic grounded template summarizing the matched records/entries with a clear offline notice.
5. **Post-Response Provenance & Safety Envelope:** Emits final SSE event containing clickable citations (`doc_id`, `doc_date`, `provenance_lane`, `quote`), `doctor_deferral_banner` (if triggered), and a 1-tap `suggested_question` payload.

### 5 Core Mobile-First UI Screens (52-Year-Old Smartphone Design)

*Design system:* Calm stone background (`#FAF8F4`), deep teal primary (`#0F5C5E`), muted sage for progress (`#4C7A63`), gentle amber for check-with-doctor (`#B4690E`), slate-blue for general leaflet (`#3F5E7A`), warm sand for *My History* (`#EFE6D5`). Readable `16–18px` local `@fontsource` typography, `48px+` tap targets, mobile bottom nav / desktop sidebar.

1. **My Story (`/`)** — Warm greeting & *"43 days until Feb 9 visit"* chip, 4 encouraging SVG trend cards (`HbA1c 8.1→6.8%`, `BP 148/92→126/78`, `Weight 71→67 kg`, `LDL 148→109`), top active conflict banner (Metformin check), chronological 2026 health timeline, and preventive status pills.
2. **Meds & History (`/history`)** — Top **Medicine Strip Organizer** (*Confirmed Active*, *Confirm Dose with Doctor*, *Old/Stopped Strips to Return*), live Conflict & Safety Watch cards, editable **My History** sections with structured forms & 1-tap quick chips (medicines, allergies, symptoms, BP diary, habits), and **"Reset Demo Data"**.
3. **Ask AI (`/ask`)** — Persisted calm chat, local Ollama status pill, starter chips (*"Which strips should I bring?"*, *"Did my blood sugar improve?"*, *"Should I take 500 or 1000 mg metformin?"*, *"Am I allergic to anything?"*), streaming responses with clickable 3-tier provenance pills, honest refusals, and 1-tap **"Add to 9 Feb Questions"**.
4. **Feb 9 Prep (`/prep`)** — Countdown card, 8-hour fasting reminder (water OK), interactive checklists, Doctor Questions list (auto-flagged conflicts + custom questions) with **`@media print` Print / Save Prep Sheet**, and **Update for My Daughter** (section toggles, Warm/Brief tone, live SSE generation, editable text, 1-tap Copy for WhatsApp/SMS).
5. **Documents (`/documents` & `/documents/$docId`)** — FTS5 search bar across all 10 PDFs, clear `Medical Record` vs. `General Clinic Leaflet` pills; tapping any doc opens its **instant 3-line plain-language summary**, key values, *"Ask AI about this document"* deep-link, and an expandable **"View original doctor's note"** verbatim drawer.

---

## 6. Build Roadmap & Verification Gates

1. **Phase 1 — Backend & PDF Ingestion:** `uv` (Python `3.12`) FastAPI project, PyMuPDF + deterministic parsers for all 10 PDFs, SQLite + FTS5 schema, Lane 2 demo seed/reset, 14 deterministic rules, REST API, and `pytest` suites (`test_ingestion`, `test_rules`, `test_api`).
2. **Phase 2 — Mobile-First Frontend Shell:** `pnpm` Vite + React + TypeScript + Tailwind + TanStack Router/Query + `@fontsource`, all 5 screens, custom SVG trend cards, 3-tier provenance pills, Medicine Strip Organizer, My History forms/chips, `@media print` Visit Prep Sheet.
3. **Phase 3 — Local AI (`qwen2.5:3b`) & Safety Guardrails:** Ollama SSE client, 5-stage grounded Q&A pipeline, Daughter Update SSE generator, deterministic offline fallback, `test_ai_safety.py`.
4. **Phase 4 — Offline Stress-Test & Submission Package:** `./start.sh` verification with Wi-Fi disconnected (zero failed network requests in DevTools), live conflict & refusal checks, mobile + desktop visual checks, `README.md`, `PROJECT_STATEMENT.md`, and ≤ 5-min demo video prep.

> **Next Step:** Please review `PLAN.md` and approve to begin **Phase 1** (or let me know any tweaks you want first).
