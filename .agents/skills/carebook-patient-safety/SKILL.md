---
name: carebook-patient-safety
description: >-
  Project-specific clinical safety, Two-Lane Truth provenance, reference-date anchoring,
  offline/8 GB RAM discipline, and calm UX rules for CareBook (Maya Example's patient portal).
  Use this skill whenever building, editing, reviewing, or testing any CareBook backend module,
  PDF parser, SQLite schema, conflict rule, Ollama prompt/SSE stream, frontend screen,
  provenance badge, Visit Prep Sheet, Daughter Update, or offline verification check.
---

# CareBook Patient Safety & Architecture

CareBook helps **Maya Example** (age 52, tea shop owner, patient `SV-0001`) understand her 10 synthetic 2026 medical documents (`mayas-documents/`), reconcile her home medicine strips against clinic records, and prepare calmly for her `2027-02-09` follow-up visit.

Follow [PLAN.md](../../PLAN.md) as the verified clinical and architectural source of truth.

## 1. Two-Lane Truth & 3 Provenance Badges

Never blend clinical document facts with patient-entered entries. Every card, timeline item, conflict alert, prep item, and AI answer must surface the exact lane it came from:

- **Lane 1a — `Medical Record`** (deep teal `#0F5C5E`)
  - Sources: Docs `01–03` and `05–10` (immutable; ingested live via PyMuPDF from `mayas-documents/`).
  - Always display document title, date (`YYYY-MM-DD`), and verbatim `source_quote` on click/expand.
- **Lane 1b — `General Clinic Leaflet`** (slate-blue `#3F5E7A`)
  - Source: Doc `04` (`04_diabetes_leaflet_2026-04-07.pdf`) only — it has no patient header.
  - Always accompany with: *"General info — Dr. A. Sample's instructions come first."*
- **Lane 2 — `My History (You entered)`** (warm sand `#EFE6D5`)
  - Source: `patient_history_items`, `doctor_questions`, `prep_checklist_items`, `daughter_update_drafts`.
  - Always display `updated_at`. `POST /api/v1/demo/reset` resets Lane 2 only and must never mutate Lane 1.

## 2. Deterministic-First Patient Safety

Never delegate arithmetic, dosing comparisons, timeline ordering, or contradiction detection to the small local LLM (`qwen2.5:3b`).

1. **Pure Python (`backend/app/rules/`) owns exactness:**
   - Lab and vital trends across all timepoints, including the embedded `2026-11-10` labs in Doc `10` (`HbA1c 6.8%`, `LDL 109 mg/dL`, `BP 126/78 mmHg`, `Weight 67 kg`, `Creatinine 0.8 mg/dL`, `Potassium 4.4 mmol/L`).
   - All 6 medicines across 2026 (`Metformin`, `Amlodipine`, `Atorvastatin`, `Losartan`, `Azithromycin`, unnamed inpatient non-penicillin IV antibiotic) plus the `Influenza (seasonal)` vaccine.
   - All 14 deterministic rules covering Document-vs-Document conflicts, live Document-vs-My-History discrepancies/symptom watches, and preventive nudges.
2. **Never advise doses or clinical decisions:**
   - On the Metformin `500 mg` vs. `1000 mg` discrepancy (Doc `05`/`10` vs. Doc `07`), NEVER tell Maya which dose to take. Surface the exact quotes calmly and offer a 1-tap **"Add to 9 Feb Questions"** action (`source_rule_code` UNIQUE for idempotent adds).
   - For medical-decision questions (*"should I stop"*, *"which dose should I take"*, *"can I take"*, *"change my dose"*): (a) show what the retrieved records state with dates/quotes, (b) deterministically refuse to prescribe or choose doses, and (c) include the 1-tap **"Add to 9 Feb Questions"** action.
3. **Retrieval Threshold Gate:**
   - When FTS5 (`document_chunks_fts`), structured observations/meds, and `patient_history_items` return no relevant match, emit a deterministic honest refusal (*"I couldn't find information about that in your 10 medical documents or your My History."*) with the **"Add to 9 Feb Questions"** action. Do not invoke Ollama to guess.
4. **Two-Lane LLM Prompt Fencing:**
   - Separate context into explicit `<PERSONAL_MEDICAL_RECORDS>`, `<GENERAL_CLINIC_LEAFLET>`, and `<MY_HISTORY>` blocks.
   - Escape or sanitize user input and FTS5 query syntax; never render raw LLM HTML (`dangerouslySetInnerHTML` forbidden).

## 3. Reference Date Anchoring

- Read `REFERENCE_DATE` strictly from `backend/app/config.py` (default `2026-12-28`, giving **43 days** to `2027-02-09`) and expose it from the API to the frontend.
- Do NOT use `datetime.now()`, `date.today()`, or `new Date()` for countdowns, recency, or overdue calculations (like annual Urine ACR last done `2026-02-10`). Use wall-clock timestamps only for metadata fields (`created_at`, `updated_at`).

## 4. 100% Offline & 8 GB RAM Envelope

- Zero external URLs, zero Google Fonts `<link>`, zero remote CDNs, zero telemetry, zero cloud API keys anywhere in `frontend/` or `backend/`.
- Local origins only: backend `http://127.0.0.1:8000`, frontend `http://127.0.0.1:5173`, Ollama `http://127.0.0.1:11434` (`qwen2.5:3b`).
- Bundle fonts locally via `@fontsource` and render trend charts with lightweight custom responsive SVG components.
- Both SSE endpoints (`POST /api/v1/chat/ask` and `POST /api/v1/daughter-update/generate`) must use explicit HTTP timeouts against Ollama and seamlessly return deterministic grounded fallbacks (plus surface the local status pill) when Ollama is stopped.

## 5. Calm UX & CareBook Brand System (Age 52 Smartphone User)

- **Brand:** **CareBook** (*"Your health, made clear"*), using `carebook-logo.png` and `carebook-favicon.png`.
- **Palette:** Stone `#FAF8F4` background, deep teal `#0F5C5E` primary & Lane 1a, sage `#4C7A63` progress, warm amber `#B4690E` routine *"Check with your doctor"* notices, slate-blue `#3F5E7A` Lane 1b leaflet, warm sand `#EFE6D5` Lane 2 *My History*.
- **Alert Restraint:** Reserve urgent red styling strictly for clinical red flags:
  - Penicillin-class medication entered in *My History* while Penicillin allergy is recorded (`HIST_PENICILLIN_ALLERGY_GAP_OR_EXPOSURE`).
  - One-leg painful/more swollen leg (Doc `05`).
  - Trouble breathing, chest pain, confusion, or returning fever (Doc `07`).
  - Sudden vision loss, new floaters, or flashes of light (Doc `08`).
- **Accessibility & Print:** `16–18px` base text (prevents mobile input zoom), `48px+` tap targets, mobile bottom nav (5 tabs) → desktop left sidebar, and clean `@media print` styles for the Feb 9 Visit Prep Sheet.

## Verification Checklist Before Finishing Any Task

- Confirm zero `http://` / `https://` non-localhost asset references in `frontend/` (`index.html`, CSS, TSX).
- Confirm no `date.today()` / `datetime.now()` / `new Date()` drives countdowns or clinical rules.
- Confirm every AI response and conflict card surfaces Lane 1a / 1b / 2 provenance cleanly.
- Run `pytest` on backend rules, ingestion, API, and AI safety tests when backend code changes.
- Verify offline behavior when Ollama is stopped (fallback + status pill) and when Wi-Fi is disconnected.
