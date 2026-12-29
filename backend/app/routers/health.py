from fastapi import APIRouter

from app.ai.ollama_client import probe_ollama
from app.config import SettingsDep
from app.db import DbDep, get_effective_reference_date
from app.models import HealthResponse
from app.rules.prep import get_next_appointment

router = APIRouter(prefix="/api/v1", tags=["health"])


@router.get("/health")
async def health(conn: DbDep, settings: SettingsDep) -> HealthResponse:
    docs_count = int(conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0])
    chunks_count = int(conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0])
    fts_count = int(conn.execute("SELECT COUNT(*) FROM document_chunks_fts").fetchone()[0])
    effective_ref, is_custom = get_effective_reference_date(conn, settings)
    _, effective_date, _ = get_next_appointment(conn, effective_ref, settings.followup_date)
    return HealthResponse(
        status="ok",
        reference_date=effective_ref.isoformat(),
        default_reference_date=settings.reference_date.isoformat(),
        is_custom_reference_date=is_custom,
        followup_date=effective_date.isoformat(),
        documents_count=docs_count,
        chunks_count=chunks_count,
        fts_count=fts_count,
        ollama=await probe_ollama(settings.ollama_base_url, settings.ollama_model),
    )
