from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import Response

from app.config import get_settings
from app.db import connect, init_schema
from app.ingest.seed import ingest_documents, seed_lane2_demo
from app.routers import ai, conflicts, documents, health, history, prep, story


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    conn = connect(settings.db_path)
    try:
        init_schema(conn)
        ingest_documents(conn, settings, force=False)
        seed_lane2_demo(conn, settings, force_reset=False)
    finally:
        conn.close()
    yield


app = FastAPI(
    title="CareBook API",
    version="0.1.0",
    description="Offline patient portal backend for Maya Example (SV-0001).",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def local_api(request: Request, call_next) -> Response:
    origin = request.headers.get("origin")
    if (
        request.method not in {"GET", "HEAD", "OPTIONS"}
        and origin is not None
        and origin not in settings.cors_origins
    ):
        return Response(status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
app.include_router(health.router)
app.include_router(story.router)
app.include_router(documents.router)
app.include_router(history.router)
app.include_router(conflicts.router)
app.include_router(prep.router)
app.include_router(ai.router)
