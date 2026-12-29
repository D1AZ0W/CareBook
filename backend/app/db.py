import re
import sqlite3
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import Depends

from app.config import Settings, SettingsDep

SCHEMA_SQL = """
-- Lane 1: Immutable clinical records ingested from mayas-documents/
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    doc_number INTEGER UNIQUE NOT NULL,
    filename TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    doc_date TEXT NOT NULL,
    provenance_lane TEXT NOT NULL CHECK(provenance_lane IN ('medical_record', 'general_leaflet')),
    is_general_info INTEGER NOT NULL DEFAULT 0,
    clinician TEXT,
    facility TEXT,
    raw_text TEXT NOT NULL,
    plain_summary_json TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL DEFAULT 1,
    section_title TEXT NOT NULL,
    content TEXT NOT NULL,
    chunk_order INTEGER NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS document_chunks_fts USING fts5(
    section_title,
    content,
    document_id UNINDEXED,
    chunk_id UNINDEXED,
    tokenize='porter unicode61'
);

CREATE TABLE IF NOT EXISTS clinical_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    observed_date TEXT NOT NULL,
    metric_key TEXT NOT NULL,
    metric_label TEXT NOT NULL,
    value_num REAL,
    value_text TEXT NOT NULL,
    unit TEXT,
    flag TEXT,
    reference_range TEXT,
    is_embedded_in_note INTEGER NOT NULL DEFAULT 0,
    context TEXT NOT NULL DEFAULT 'outpatient',
    source_quote TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS medication_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    event_date TEXT NOT NULL,
    medicine_name TEXT NOT NULL,
    dose TEXT,
    frequency TEXT,
    timing_note TEXT,
    action TEXT NOT NULL,
    authority TEXT NOT NULL,
    source_quote TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS allergies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    allergen TEXT NOT NULL,
    reaction TEXT,
    notes TEXT,
    source_quote TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clinical_timeline_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    event_date TEXT NOT NULL,
    chapter_title TEXT NOT NULL,
    headline TEXT NOT NULL,
    plain_detail TEXT NOT NULL,
    mood TEXT NOT NULL,
    source_quote TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS preventive_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_key TEXT UNIQUE NOT NULL,
    label TEXT NOT NULL,
    last_done_date TEXT,
    next_due_date TEXT,
    status TEXT NOT NULL,
    details TEXT NOT NULL,
    source_doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    source_quote TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS followup_actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action_key TEXT UNIQUE NOT NULL,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    target_date TEXT NOT NULL,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    details TEXT NOT NULL,
    source_quote TEXT NOT NULL
);

-- Lane 2: Editable patient data (resettable via POST /api/v1/demo/reset)
CREATE TABLE IF NOT EXISTS patient_history_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL CHECK(
        category IN (
            'medicine',
            'allergy',
            'condition',
            'past_illness',
            'family_history',
            'symptom',
            'habit',
            'bp_reading'
        )
    ),
    label TEXT NOT NULL,
    structured_json TEXT NOT NULL DEFAULT '{}',
    notes TEXT NOT NULL DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    recorded_date TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS doctor_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    appointment_id INTEGER REFERENCES appointments(id) ON DELETE CASCADE,
    question_text TEXT NOT NULL,
    reason_text TEXT NOT NULL DEFAULT '',
    source_lane TEXT NOT NULL CHECK(
        source_lane IN ('medical_record', 'general_leaflet', 'my_history', 'custom')
    ),
    source_doc_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    source_rule_code TEXT UNIQUE,
    source_quote TEXT,
    is_checked INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prep_checklist_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    appointment_id INTEGER REFERENCES appointments(id) ON DELETE CASCADE,
    item_key TEXT UNIQUE NOT NULL,
    label TEXT NOT NULL,
    category TEXT NOT NULL CHECK(category IN ('fasting', 'strips', 'discuss')),
    source_doc_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    source_quote TEXT,
    is_completed INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS appointments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    appointment_date TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    outcome_notes TEXT NOT NULL DEFAULT '',
    fasting_required INTEGER NOT NULL DEFAULT 0,
    source_type TEXT NOT NULL CHECK(source_type IN ('document', 'my_history')),
    source_doc_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    original_doc_date TEXT,
    is_primary INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'upcoming' CHECK(
        status IN ('upcoming', 'completed', 'missed', 'cancelled')
    ),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL DEFAULT 'default',
    role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    citations_json TEXT NOT NULL DEFAULT '[]',
    safety_flags_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS daughter_update_drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tone TEXT NOT NULL DEFAULT 'warm',
    included_sections_json TEXT NOT NULL DEFAULT '[]',
    draft_text TEXT NOT NULL,
    citations_json TEXT NOT NULL DEFAULT '[]',
    context_key TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS demo_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_ai_explanations (
    document_id INTEGER PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
    model TEXT NOT NULL,
    summary TEXT NOT NULL,
    key_points_json TEXT NOT NULL,
    what_this_means_for_you TEXT NOT NULL,
    disclaimer TEXT,
    generated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_obs_metric_date
    ON clinical_observations(metric_key, observed_date);
CREATE INDEX IF NOT EXISTS idx_med_name_date
    ON medication_events(medicine_name, event_date);
CREATE INDEX IF NOT EXISTS idx_chunks_doc
    ON document_chunks(document_id, chunk_order);
CREATE INDEX IF NOT EXISTS idx_history_cat_active
    ON patient_history_items(category, is_active);
CREATE INDEX IF NOT EXISTS idx_allergies_doc
    ON allergies(document_id);
CREATE INDEX IF NOT EXISTS idx_appointments_date
    ON appointments(status, appointment_date);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    # Idempotent column migration for existing local SQLite databases.
    for table in ("doctor_questions", "prep_checklist_items"):
        cols = {str(r["name"]) for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if "appointment_id" not in cols:
            conn.execute(
                f"ALTER TABLE {table} ADD COLUMN appointment_id INTEGER "
                "REFERENCES appointments(id) ON DELETE CASCADE"
            )
    draft_cols = {
        str(r["name"]) for r in conn.execute("PRAGMA table_info(daughter_update_drafts)").fetchall()
    }
    if "context_key" not in draft_cols:
        conn.execute(
            "ALTER TABLE daughter_update_drafts ADD COLUMN context_key TEXT NOT NULL DEFAULT ''"
        )
    appt_cols = {str(r["name"]) for r in conn.execute("PRAGMA table_info(appointments)").fetchall()}
    if "outcome_notes" not in appt_cols:
        conn.execute("ALTER TABLE appointments ADD COLUMN outcome_notes TEXT NOT NULL DEFAULT ''")
    # Rebuild appointments table once so existing local DBs accept status='missed'.
    appt_ddl_row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'appointments'"
    ).fetchone()
    if appt_ddl_row and "'missed'" not in str(appt_ddl_row["sql"]):
        conn.execute("PRAGMA foreign_keys = OFF;")
        with conn:
            conn.execute(
                """
                CREATE TABLE appointments_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    appointment_date TEXT NOT NULL,
                    location TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    outcome_notes TEXT NOT NULL DEFAULT '',
                    fasting_required INTEGER NOT NULL DEFAULT 0,
                    source_type TEXT NOT NULL CHECK(source_type IN ('document', 'my_history')),
                    source_doc_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
                    original_doc_date TEXT,
                    is_primary INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'upcoming' CHECK(
                        status IN ('upcoming', 'completed', 'missed', 'cancelled')
                    ),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                INSERT INTO appointments_new (
                    id, title, appointment_date, location, notes, outcome_notes,
                    fasting_required, source_type, source_doc_id, original_doc_date,
                    is_primary, status, created_at, updated_at
                )
                SELECT id, title, appointment_date, location, notes, outcome_notes,
                       fasting_required, source_type, source_doc_id, original_doc_date,
                       is_primary, status, created_at, updated_at
                FROM appointments
                """
            )
            conn.execute("DROP TABLE appointments")
            conn.execute("ALTER TABLE appointments_new RENAME TO appointments")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_appointments_date "
                "ON appointments(status, appointment_date)"
            )
        conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_questions_visit_checked "
        "ON doctor_questions(appointment_id, is_checked)"
    )
    if "replaces_id" not in appt_cols:
        conn.execute(
            "ALTER TABLE appointments ADD COLUMN replaces_id INTEGER "
            "REFERENCES appointments(id) ON DELETE SET NULL"
        )
    conn.commit()


def sanitize_fts5_query(raw: str) -> str:
    """Turn arbitrary user input into safe quoted FTS5 terms (prefix wildcard only for 4+ chars)."""
    tokens = re.findall(r"[A-Za-z0-9]+(?:\.[0-9]+)?", raw)
    cleaned = [tok for tok in tokens if tok]
    if not cleaned:
        return ""
    return " ".join(f'"{tok}"*' if len(tok) >= 4 else f'"{tok}"' for tok in cleaned)


def get_db(settings: SettingsDep) -> Iterator[sqlite3.Connection]:
    conn = connect(settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


DbDep = Annotated[sqlite3.Connection, Depends(get_db)]


def get_effective_reference_date(
    conn: sqlite3.Connection,
    settings: Settings,
) -> tuple[date, bool]:
    row = conn.execute("SELECT value FROM demo_settings WHERE key = 'reference_date'").fetchone()
    if row:
        try:
            parsed = date.fromisoformat(str(row["value"]).strip())
            return parsed, parsed != settings.reference_date
        except ValueError:
            pass
    return settings.reference_date, False


def get_runtime_settings(conn: DbDep, settings: SettingsDep) -> Settings:
    ref_date, is_custom = get_effective_reference_date(conn, settings)
    if not is_custom:
        return settings
    return settings.model_copy(update={"reference_date": ref_date})


RuntimeSettingsDep = Annotated[Settings, Depends(get_runtime_settings)]
