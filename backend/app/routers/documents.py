import json
import sqlite3
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.config import SettingsDep
from app.db import DbDep, sanitize_fts5_query
from app.ingest.summaries import normalize_plain_summary
from app.models import (
    DocumentChunk,
    DocumentDetail,
    DocumentSearchResponse,
    DocumentSummary,
    MedicationEventOut,
    ObservationOut,
    PlainSummary,
)

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


def _row_to_summary(
    row: sqlite3.Row,
    *,
    match_snippet: str | None = None,
    match_section: str | None = None,
) -> DocumentSummary:
    summary = normalize_plain_summary(
        PlainSummary.model_validate(json.loads(str(row["plain_summary_json"])))
    )
    return DocumentSummary(
        id=int(row["id"]),
        doc_number=int(row["doc_number"]),
        filename=str(row["filename"]),
        title=str(row["title"]),
        doc_type=str(row["doc_type"]),
        doc_date=str(row["doc_date"]),
        provenance_lane=str(row["provenance_lane"]),
        is_general_info=bool(row["is_general_info"]),
        clinician=row["clinician"],
        facility=row["facility"],
        plain_summary=summary,
        match_snippet=match_snippet,
        match_section=match_section,
        has_ai_explanation=bool(row["has_ai_explanation"]),
    )


@router.get("")
def list_documents(
    conn: DbDep,
    settings: SettingsDep,
    q: Annotated[str | None, Query(max_length=200)] = None,
    doc_type: Annotated[str | None, Query(max_length=60)] = None,
    provenance_lane: Annotated[str | None, Query(max_length=40)] = None,
) -> DocumentSearchResponse:
    cleaned_q = q.strip() if q else ""
    filters: list[str] = []
    params: list[object] = []

    if doc_type:
        filters.append("d.doc_type = ?")
        params.append(doc_type)
    if provenance_lane:
        filters.append("d.provenance_lane = ?")
        params.append(provenance_lane)

    if cleaned_q:
        fts_query = sanitize_fts5_query(cleaned_q)
        if not fts_query:
            return DocumentSearchResponse(query=cleaned_q, total=0, items=[])
        where_extra = f"AND {' AND '.join(filters)}" if filters else ""
        sql = f"""
            SELECT
                d.*,
                CASE WHEN e.document_id IS NOT NULL THEN 1 ELSE 0 END AS has_ai_explanation,
                snippet(document_chunks_fts, 1, '', '', '…', 20) AS match_snippet,
                document_chunks_fts.section_title AS match_section,
                bm25(document_chunks_fts) AS rank
            FROM document_chunks_fts
            JOIN documents d ON d.id = document_chunks_fts.document_id
            LEFT JOIN document_ai_explanations e ON e.document_id = d.id AND e.model = ?
            WHERE document_chunks_fts MATCH ?
            {where_extra}
            ORDER BY rank ASC, d.doc_date ASC
        """
        rows = conn.execute(sql, [settings.ollama_model, fts_query, *params]).fetchall()
        seen: set[int] = set()
        items: list[DocumentSummary] = []
        for row in rows:
            doc_id = int(row["id"])
            if doc_id in seen:
                continue
            seen.add(doc_id)
            items.append(
                _row_to_summary(
                    row,
                    match_snippet=str(row["match_snippet"]),
                    match_section=str(row["match_section"]),
                )
            )
        return DocumentSearchResponse(query=cleaned_q, total=len(items), items=items)

    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ""
    rows = conn.execute(
        f"""
        SELECT d.*, CASE WHEN e.document_id IS NOT NULL THEN 1 ELSE 0 END AS has_ai_explanation
        FROM documents d
        LEFT JOIN document_ai_explanations e ON e.document_id = d.id AND e.model = ?
        {where_clause}
        ORDER BY d.doc_date ASC, d.doc_number ASC
        """,
        [settings.ollama_model, *params],
    ).fetchall()
    items = [_row_to_summary(row) for row in rows]
    return DocumentSearchResponse(query=None, total=len(items), items=items)


@router.get("/{doc_id}")
def get_document(doc_id: int, conn: DbDep, settings: SettingsDep) -> DocumentDetail:
    row = conn.execute(
        """
        SELECT d.*, CASE WHEN e.document_id IS NOT NULL THEN 1 ELSE 0 END AS has_ai_explanation
        FROM documents d
        LEFT JOIN document_ai_explanations e ON e.document_id = d.id AND e.model = ?
        WHERE d.id = ?
        """,
        (settings.ollama_model, doc_id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")

    chunk_rows = conn.execute(
        """
        SELECT * FROM document_chunks
        WHERE document_id = ?
        ORDER BY chunk_order ASC
        """,
        (doc_id,),
    ).fetchall()
    chunks = [
        DocumentChunk(
            id=int(c["id"]),
            document_id=int(c["document_id"]),
            page_number=int(c["page_number"]),
            section_title=str(c["section_title"]),
            content=str(c["content"]),
            chunk_order=int(c["chunk_order"]),
        )
        for c in chunk_rows
    ]

    obs_rows = conn.execute(
        """
        SELECT * FROM clinical_observations
        WHERE document_id = ?
        ORDER BY id ASC
        """,
        (doc_id,),
    ).fetchall()
    observations = [
        ObservationOut(
            id=int(o["id"]),
            document_id=int(o["document_id"]),
            doc_title=str(row["title"]),
            observed_date=str(o["observed_date"]),
            metric_key=str(o["metric_key"]),
            metric_label=str(o["metric_label"]),
            value_num=o["value_num"],
            value_text=str(o["value_text"]),
            unit=o["unit"],
            flag=o["flag"],
            reference_range=o["reference_range"],
            is_embedded_in_note=bool(o["is_embedded_in_note"]),
            context=str(o["context"]),
            source_quote=str(o["source_quote"]),
        )
        for o in obs_rows
    ]

    med_rows = conn.execute(
        """
        SELECT * FROM medication_events
        WHERE document_id = ?
        ORDER BY id ASC
        """,
        (doc_id,),
    ).fetchall()
    medications = [
        MedicationEventOut(
            id=int(m["id"]),
            document_id=int(m["document_id"]),
            doc_title=str(row["title"]),
            event_date=str(m["event_date"]),
            medicine_name=str(m["medicine_name"]),
            dose=m["dose"],
            frequency=m["frequency"],
            timing_note=m["timing_note"],
            action=str(m["action"]),
            authority=str(m["authority"]),
            source_quote=str(m["source_quote"]),
        )
        for m in med_rows
    ]

    base = _row_to_summary(row)
    return DocumentDetail(
        **base.model_dump(),
        raw_text=str(row["raw_text"]),
        chunks=chunks,
        observations=observations,
        medication_events=medications,
    )
