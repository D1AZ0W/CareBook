# Vectrah Take-Home Assignment — Project Blueprint (for Antigravity)

> **Purpose of this document:** Complete product, clinical, UX, and technical specification for building Maya's offline, AI-powered patient portal. Use this alongside Maya's 10 synthetic PDF documents (`01` through `10`).

---

## 1. Assignment Overview & Hard Constraints

* **Company:** Vectrah Technology Pvt. Ltd. (Software Engineering Intern — Take-Home Assignment)
* **Current Simulated Date:** **28 December 2026** (all timelines, countdowns, and "current" states must anchor to this date)
* **Submission Deadline:** Sunday, 3 January 2027, 11:59 pm Nepal time
* **Deliverables:**
  1. Code repository (frontend + backend + clear local setup instructions)
  2. One-page project statement (idea, key decisions & reasons, what did not work, known limitations, hardware used, AI tools disclosed)
  3. $\le$ 5-minute demo video showing the portal running **with the internet disconnected**

### Non-Negotiable Rules

1. **100% Local / Offline Operation:** Must run with the internet completely disconnected. No external API calls, no cloud LLMs, no CDN fonts/scripts that break offline. Must be designed to run comfortably on an **ordinary 8 GB RAM laptop** (even though dev/demo is on a 16 GB RAM laptop).
2. **Strict Source Grounding ("Two-Lane Truth"):** Every piece of health information shown or generated must come strictly from either **(a) the 10 provided documents** or **(b) Maya's own "My History" entries**, and the UI must always make it crystal clear which lane it came from.
3. **Patient Safety & Honesty:** Must never give medical advice or decide medication doses. Must honestly say when information is missing from the records and defer clinical decisions to her doctor.

### Evaluation Rubric (100 Points)

* **Technical ability (35 pts):** Working, well-built frontend + backend, clean offline setup.
* **Creativity (30 pts):** Original, deeply grounded in Maya's real situation.
* **Effort and depth (20 pts):** Tested, refined, edge cases handled, thoughtful trade-offs.
* **Care for the patient (15 pts):** Truthful, calm, clear, aware of its limits.
* **Guiding principle:** *A single idea developed with care will be valued above a long list of features.*

---

## 2. Patient Profile & Clinical Intelligence (From the 10 PDFs)

### Who is Maya?

* **Name:** Maya Example | **Age:** 52 | **Sex:** F | **Patient No:** SV-0001
* **Life context:** Runs a small tea shop (on her feet most of the day), reads well, uses a smartphone daily, has a daughter living abroad who asks for health updates.
* **Conditions:** Type 2 diabetes, High blood pressure, High cholesterol (diagnosed Feb 2026).
* **Allergy:** **Penicillin (skin rash)** — critical safety fact repeated across visits and hospital stay.
* **Family history:** Mother had Type 2 diabetes; Father had high blood pressure.

### Complete 2026 Document Inventory

| \# | Date (2026) | File | Key Clinical Takeaway |
| :--- | :--- | :--- | :--- |
| 01 | 10 Feb | `01_visit_note_2026-02-10.pdf` | Initial diagnosis (T2D, HTN). Drank 6–8 sweet milk teas/day. Started **Metformin 500 mg BD** & **Amlodipine 5 mg OD**. BP 148/92, Wt 71 kg, HbA1c 8.1%. |
| 02 | 10 Feb | `02_lab_report_2026-02-10.pdf` | Fasting labs: HbA1c 8.1% (H), Fasting glucose 162 (H), LDL 148 (H), Total Chol 232 (H), HDL 44 (L), Triglycerides 200 (H). Kidneys/Liver/Thyroid normal (Creatinine 0.8, eGFR 89, Urine ACR 18). |
| 03 | 24 Feb | `03_prescription_2026-02-24.pdf` | 2-week review. BP 142/90, Wt 71 kg. Early metformin loose stools settled. Started **Atorvastatin 10 mg ON** (night). Warned to report unexplained muscle pain/weakness. |
| 04 | 07 Apr | `04_diabetes_leaflet_2026-04-07.pdf` | **General educational leaflet** (NOT personal instructions: *"Your own doctor's instructions come first"*). Plate method (roti/rice/dal/veg), 30 min walking, daily foot care, low blood sugar signs, yearly checkup schedule. |
| 05 | 12 May | `05_visit_note_2026-05-12.pdf` | Both ankles swollen since March (amlodipine side effect). Cut tea to 2 cups/day, walks 20 min/day. BP 138/86, Wt 69 kg. **Stopped Amlodipine**, **Started Losartan 50 mg OD morning**, **Increased Metformin to 1000 mg BD**, continued Atorvastatin 10 mg. |
| 06 | 12 May | `06_lab_report_2026-05-12.pdf` | Fasting labs: HbA1c improved 8.1 → **7.2%**, Fasting glucose 162 → **131**, LDL 148 → **112**, Total Chol 232 → **190** (now normal), Creatinine 0.8, Potassium 4.3. |
| 07 | 19 Jul | `07_discharge_summary_2026-07-19.pdf` | Hospitalized 17–19 Jul for **chest infection** (lower right lung). Treated with IV non-penicillin antibiotic. Given **Azithromycin 500 mg OD × 3 days (finished)**. **CRITICAL CONTRADICTION:** Lists *"Regular medicines (as told by the patient, not checked against records): Metformin 500 mg twice daily..."* and says *"No changes were made."* |
| 08 | 02 Aug | `08_eye_screening_2026-08-02.pdf` | First yearly diabetic eye screening: **No diabetic eye disease** in either eye. Distance vision R 6/9, L 6/6. Reassuring result. Repeat in 12 months (Aug 2027). |
| 09 | 15 Sep | `09_vaccination_record_2026-09-15.pdf` | **Influenza vaccine** given (next due Sept 2027). **Pneumonia vaccine** mentioned but not given — to be discussed with doctor. |
| 10 | 10 Nov | `10_visit_note_2026-11-10.pdf` | Feels well, no ankle swelling, recovered from July infection, walks 30 min/day, **tea with zero sugar**. Confused by old medicine strips at home. **Embedded labs:** HbA1c **6.8%**, LDL **109**, BP **126/78**, Wt **67 kg**, Creatinine 0.8, Potassium 4.4. **Increased Atorvastatin to 20 mg ON**. *"Continue all other regular medicines at the doses set on 2026-05-12."* **Next visit: 9 Feb 2027** (8-hour fasting blood test, water allowed; bring all medicines; discuss pneumonia vaccine; watch for muscle pain/weakness). |

### Hidden Clinical Findings Our App Must Surface

1. **The Metformin 500 mg vs. 1000 mg Conflict (Hero Safety Catch):** May 12 clinic note increased Metformin to **1000 mg BD**; July 19 hospital discharge summary wrote **500 mg BD** (unverified patient recall); Nov 10 clinic note said *"continue doses set on 2026-05-12"* without printing the number. The portal must calmly flag this conflict and offer a 1-click **"Add to 9 Feb Doctor Questions"** button—never telling Maya which dose to take.
2. **The "Drawer of Old Strips":** Maya's active vs. superseded strips:
   * **Active:** Losartan 50 mg (morning), Atorvastatin 20 mg (night), Metformin (confirm 1000 mg vs. 500 mg with doctor).
   * **Stopped / Return to Pharmacy:** Amlodipine 5 mg (stopped May 12), Azithromycin 500 mg (3-day course finished July), Atorvastatin 10 mg (old strength replaced Nov 10), Metformin 500 mg (old/conflicting strength).
3. **Embedded November Labs:** Nov 10 lab values (HbA1c 6.8%, LDL 109, Creatinine 0.8, K 4.4) are inside a *visit note*, not a lab PDF. Our parser/data model must unify all 3 timepoints (Feb → May → Nov) so trend charts are complete.
4. **The Encouraging Progress Story:** Every metric is moving in the right direction (HbA1c 8.1 → 7.2 → 6.8%; BP 148/92 → 138/86 → 126/78; Weight 71 → 69 → 67 kg; LDL 148 → 112 → 109; clear eye scan; 0 sugar in tea; 30-min walks).
5. **9 Feb 2027 Appointment Readiness (43 days from 28 Dec 2026):** 8-hour fasting test (water allowed), bring all medicine strips, discuss pneumonia vaccine, confirm Metformin dose, check if yearly Urine ACR kidney test is due (last done 10 Feb 2026), report any unexplained muscle pain/weakness from Atorvastatin 20 mg.
6. **General Leaflet vs. Personal Record:** Clearly distinguish Document 04 (general diabetes guidance) from Dr. A. Sample's personal instructions.

---

## 3. Chosen Creative Direction & User Experience

### Selected Hero Concept: **Direction 2 — "My 2026 Health Story & Feb 9 Prep"**

* **Empathy-First Core:** Frame the app as Maya's calm, mobile-first personal health companion—not a hospital EHR. Instead of intimidating medical tables, organize around human questions:
  1. **My 2026 Story (Home):** A warm, scrollable visual timeline of Maya's year (Feb Diagnosis → May Turnaround → Jul Hospital Recovery → Aug/Sep Preventive Care → Nov Wins → **Feb 9 Readiness**), paired with plain-language progress cards (HbA1c, BP, Weight, LDL) that celebrate her effort.
  2. **My History & Medicine Check:** Editable **"My History"** section (current medicines/strips at home, allergies, family history, symptoms, blood pressure/habit logs). Automatically runs **deterministic cross-checks** comparing Maya's entries against her 10 documents (e.g., flagging if she still logs Amlodipine 5 mg, Atorvastatin 10 mg, Metformin 500 mg, or logs "muscle pain" after her Nov Atorvastatin increase).
  3. **Feb 9 Visit Prep & Daughter Update (Signature Output):**
     * **Visit Prep Sheet:** Countdown to 9 Feb 2027, fasting instructions (8 hrs, water OK), strips-to-bring checklist, auto-collected questions from detected conflicts/symptoms + Maya's custom questions, and a clean print/view mode.
     * **Update for My Daughter:** One-click, locally generated warm plain-language summary of Maya's year and current status (with toggles for what to include/hide, editable text, and Copy button for WhatsApp/SMS).
  4. **Document Library & Grounded AI Assistant ("Ask About My Health"):**
     * Tap any of the 10 documents to see a **3-line plain-language summary** first, with an expandable **"View original doctor's note"** drawer.
     * Chat/Q&A interface where every answer displays explicit provenance pills (**`From: [Document Name, Date]`** vs. **`From: My History`**), refuses cleanly when info isn't in the records, and routes medical decision questions to a 1-click **"Add to 9 Feb Questions"** button.

### Design Language (52-Year-Old Smartphone User)

* **Mobile-first responsive layout** (bottom nav bar on mobile, clean sidebar/top nav on desktop).
* **Typography & Accessibility:** 16–18px readable base font, high contrast, generous tap targets.
* **Color Palette:** Warm, calm neutrals (soft off-white/stone background, deep teal primary, muted sage for progress, gentle amber for *"Check with your doctor"* notices—avoiding scary red error banners).

---

## 4. Technical Architecture & Stack

### Development & Target Hardware

* **Dev / Demo Machine:** ASUS VivoBook 16, AMD Ryzen 5 2500U, 16 GB RAM, NVIDIA GTX 1050.
* **Target Constraint:** Must stay well within an **8 GB RAM** envelope and run **100% offline**. (Document the ASUS VivoBook specs transparently in the one-page statement while noting the small model footprint fits 8 GB RAM.)

### Tech Stack

* **Frontend:** React + TypeScript + Tailwind CSS + **TanStack** (`@tanstack/react-query` for server state/caching, `@tanstack/react-router` if helpful or clean lightweight routing) + Lucide icons + lightweight charting (e.g., Recharts or custom SVG sparklines). All assets bundled locally (zero CDN dependencies).
* **Backend:** **FastAPI** (Python, Pydantic v2) + **SQLite** (single local `.db` file + **SQLite FTS5** for zero-RAM-overhead BM25 full-text search).
* **Local AI Runtime:** **Ollama** (or `llama.cpp` server) running a quantized small model:
  * **Primary pick:** `qwen2.5:3b` (\~2.0 GB RAM) or `llama3.2:3b` (\~2.0 GB RAM) — fast on CPU/GTX 1050, fits easily inside 8 GB RAM alongside browser + FastAPI + screen recorder.
* **Voice (Optional Stretch Goal — Phase 2 Only):** Do **not** build voice until the entire core app is tested and bulletproof. Only add local speech-to-text (e.g., `faster-whisper` `tiny`/`base` locally) if accuracy and speed are rock-solid offline without bloating RAM.

### Hybrid Deterministic + Local LLM Pipeline

* **Deterministic Backend (Exactness & Safety — Zero Hallucination):**
  * Seed/parse all 10 PDFs into structured SQLite tables (`documents`, `document_chunks`, `lab_results`, `medication_events`, `timeline_events`) + FTS5 index.
  * Compute lab trends (Feb → May → Nov), active vs. stopped medicine states, and **Conflict Detection Rules** (Document-vs-Document and Document-vs-MyHistory) in pure Python.
* **Local LLM (Human Warmth & Plain Language):**
  * Plain-language document explanations.
  * Grounded Q&A over retrieved FTS5 chunks + Maya's current `My History` JSON.
  * Drafting the warm, customizable **"Update for My Daughter"** message.
  * Turning detected conflicts into polite, clear questions for Dr. A. Sample.

### Strict AI Safety & Provenance Guardrails

1. **Two-Lane Prompt Context:** Pass retrieved document excerpts in a `<CLINICAL_DOCUMENTS>` block (with exact filename + date) and Maya's self-entered data in a `<MY_HISTORY>` block (with `updated_at`).
2. **Retrieval Threshold Gating:** If FTS5 returns no relevant chunks and `My History` has no matching entry, return a deterministic honest fallback: *"I couldn't find information about that in your 10 medical documents or your saved history."*
3. **Medical-Decision Interceptor:** Detect clinical decision intent (e.g., *"should I stop"*, *"which dose should I take"*, *"can I take"*) and ensure the response declines to give medical advice while offering a 1-click **"Add to 9 Feb Doctor Questions"** action.
4. **Structured Citation Output:** Return source pills alongside every AI response so the user can click to inspect the exact source excerpt.

---

## 5. Recommended Database Schema (SQLite)

* `documents`: `id`, `filename`, `title`, `doc_type` (`visit_note`, `lab_report`, `prescription`, `discharge_summary`, `eye_screening`, `vaccination`, `leaflet`), `doc_date`, `is_general_info` (bool), `raw_text`, `plain_summary`
* `document_chunks` + `document_chunks_fts` (FTS5): `id`, `document_id`, `section_title`, `content`
* `lab_observations`: `id`, `document_id`, `observed_date`, `metric_name` (`HbA1c`, `Fasting Glucose`, `LDL`, `BP Systolic`, `BP Diastolic`, `Weight`, `Creatinine`, `Potassium`), `value`, `unit`, `flag` (`H`, `L`, `Normal`), `reference_range`
* `medication_events`: `id`, `document_id`, `event_date`, `medicine_name`, `dose`, `frequency`, `status` (`started`, `increased`, `continued`, `stopped`, `short_course_completed`, `unverified_patient_report`), `notes`
* `patient_history`: `id`, `category` (`medicine`, `allergy`, `condition`, `family_history`, `symptom`, `habit`, `bp_reading`), `label`, `details`, `updated_at`
* `doctor_questions`: `id`, `question_text`, `source_type` (`conflict`, `symptom`, `document`, `custom`), `source_ref`, `is_checked`, `created_at`

---

## 6. Suggested Build Phases (Dec 28 → Jan 3)

1. **Phase 1 — Data & Backend Foundation:** Set up FastAPI + SQLite + PDF ingestion/seeding for all 10 PDFs, FTS5 search, `My History` CRUD, `doctor_questions` CRUD, and deterministic conflict-detection endpoints.
2. **Phase 2 — Mobile-First Frontend Shell:** Set up React + TypeScript + Tailwind + TanStack Query. Build the 4 core views: **My 2026 Story**, **My History & Medicine Check**, **Feb 9 Visit Prep & Daughter Update**, and **Documents**.
3. **Phase 3 — Local LLM Integration & Safety Guardrails:** Connect local Ollama (`qwen2.5:3b`), implement grounded Q&A with two-lane provenance pills, retrieval gating, defer-to-doctor button, and Daughter Update generation.
4. **Phase 4 — Offline Stress-Test & Polish:** Disconnect Wi-Fi completely, test every edge case (updating My History live, triggering conflicts, asking out-of-scope questions, checking mobile + desktop layouts), write clean README + one-page project statement, and record the $\le$ 5-minute offline demo video.