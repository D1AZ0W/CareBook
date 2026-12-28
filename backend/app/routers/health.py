import httpx
from fastapi import APIRouter

from app.config import SettingsDep
from app.db import DbDep
from app.models import HealthResponse, OllamaStatus

router = APIRouter(prefix="/api/v1", tags=["health"])


def _probe_ollama(base_url: str, model: str) -> OllamaStatus:
    url = f"{base_url.rstrip('/')}/api/tags"
    try:
        resp = httpx.get(url, timeout=0.5)
        if resp.status_code == 200:
            payload = resp.json()
            models = [m.get("name", "") for m in payload.get("models", [])]
            available = any(name == model or name.startswith(f"{model}:") for name in models)
            return OllamaStatus(
                reachable=True,
                base_url=base_url,
                model=model,
                model_available=available,
            )
    except (httpx.HTTPError, ValueError):
        pass
    return OllamaStatus(
        reachable=False,
        base_url=base_url,
        model=model,
        model_available=False,
    )


@router.get("/health")
def health(conn: DbDep, settings: SettingsDep) -> HealthResponse:
    docs_count = int(conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0])
    chunks_count = int(conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0])
    fts_count = int(conn.execute("SELECT COUNT(*) FROM document_chunks_fts").fetchone()[0])
    return HealthResponse(
        status="ok",
        reference_date=settings.reference_date.isoformat(),
        followup_date=settings.followup_date.isoformat(),
        documents_count=docs_count,
        chunks_count=chunks_count,
        fts_count=fts_count,
        ollama=_probe_ollama(settings.ollama_base_url, settings.ollama_model),
    )
