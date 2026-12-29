from typing import Annotated

from fastapi import APIRouter, Body, Query

from app.ai.services import (
    ask_carebook,
    clear_chat_history,
    explain_document,
    generate_daughter_update,
    get_chat_history,
    get_latest_daughter_update,
    preview_daughter_update,
    save_latest_daughter_update,
)
from app.db import DbDep, RuntimeSettingsDep
from app.models import (
    AskRequest,
    AskResponse,
    ChatClearResponse,
    ChatHistoryResponse,
    DaughterUpdateDraftOut,
    DaughterUpdateGenerateRequest,
    DaughterUpdateSaveRequest,
    DocumentExplanationResponse,
    ExplainDocumentRequest,
)

router = APIRouter(prefix="/api/v1/ai", tags=["ai"])


@router.post("/ask")
async def post_ask(
    payload: AskRequest,
    conn: DbDep,
    settings: RuntimeSettingsDep,
) -> AskResponse:
    return await ask_carebook(conn, settings, payload)


@router.get("/chat")
def get_chat(
    conn: DbDep,
    session_id: Annotated[str, Query(max_length=64)] = "default",
) -> ChatHistoryResponse:
    return get_chat_history(conn, session_id=session_id)


@router.delete("/chat")
def delete_chat(
    conn: DbDep,
    session_id: Annotated[str, Query(max_length=64)] = "default",
) -> ChatClearResponse:
    return clear_chat_history(conn, session_id=session_id)


@router.post("/explain-document/{doc_id}")
async def post_explain_document(
    doc_id: int,
    conn: DbDep,
    settings: RuntimeSettingsDep,
    payload: Annotated[ExplainDocumentRequest | None, Body()] = None,
) -> DocumentExplanationResponse:
    regenerate = payload.regenerate if payload is not None else False
    return await explain_document(conn, settings, doc_id, regenerate=regenerate)


@router.post("/daughter-update/preview")
def post_daughter_update_preview(
    payload: DaughterUpdateGenerateRequest,
    conn: DbDep,
    settings: RuntimeSettingsDep,
) -> DaughterUpdateDraftOut:
    return preview_daughter_update(conn, settings, payload)


@router.post("/daughter-update")
async def post_daughter_update(
    payload: DaughterUpdateGenerateRequest,
    conn: DbDep,
    settings: RuntimeSettingsDep,
) -> DaughterUpdateDraftOut:
    return await generate_daughter_update(conn, settings, payload)


@router.get("/daughter-update/latest")
def get_daughter_update_latest(
    conn: DbDep,
    settings: RuntimeSettingsDep,
) -> DaughterUpdateDraftOut:
    return get_latest_daughter_update(conn, settings)


@router.put("/daughter-update/latest")
def put_daughter_update_latest(
    payload: DaughterUpdateSaveRequest,
    conn: DbDep,
    settings: RuntimeSettingsDep,
) -> DaughterUpdateDraftOut:
    return save_latest_daughter_update(conn, settings, payload)
