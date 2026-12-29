import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from ....core.exceptions import AppError, InvalidRequest
from ....integrations.path_1_client import AUDIO_TYPES, MAX_RECORDING_BYTES, Transcript
from ....modules.children import service
from ....modules.children.schemas import ChildCreate, ChildOut, ChildUpdate
from ....modules.progress import service as progress_service
from ....modules.queries import service as queries_service
from ....modules.queries.service import QueryIn, QueryOut
from ....modules.recommendations import persistence as recommendations_service
from ....modules.recommendations.persistence import Batch, Complete, Generate, Receipt
from ....modules.recommendations.service import Recommendations
from ....modules.results import service as results_service
from ....modules.sessions import service as sessions_service
from ....modules.sessions.schemas import SessionOut
from ....schemas.common import ERROR_RESPONSES, ErrorResponse, Page, PathName
from ....schemas.result import ChildProgress, ResultPage
from ...deps import DB, CurrentUser, Registry

router = APIRouter(prefix="/children", tags=["Children"], responses=ERROR_RESPONSES)


class SessionPage(Page):
    items: list[SessionOut]


@router.post("", response_model=ChildOut, status_code=status.HTTP_201_CREATED, summary="Add a child")
async def create_child(body: ChildCreate, db: DB, user: CurrentUser):
    return await service.create(db, user, body)


@router.get("", response_model=list[ChildOut], summary="Your children")
async def list_children(db: DB, user: CurrentUser):
    return await service.list_for_user(db, user)


@router.get("/{child_id}", response_model=ChildOut)
async def get_child(child_id: uuid.UUID, db: DB, user: CurrentUser):
    return await service.get(db, user, child_id)


@router.patch("/{child_id}", response_model=ChildOut, summary="Update a child (owner only)")
async def update_child(child_id: uuid.UUID, body: ChildUpdate, db: DB, user: CurrentUser):
    return await service.update(db, user, child_id, body)


class DeletionStatus(BaseModel):
    child_id: uuid.UUID
    status: Literal["pending", "completed"]


@router.get("/{child_id}/deletion-status", response_model=DeletionStatus)
async def deletion_status(child_id: uuid.UUID, db: DB, user: CurrentUser):
    row = await service.deletion_status(db, user, child_id)
    return DeletionStatus(child_id=child_id, status="completed" if row.completed_at else "pending")


@router.delete(
    "/{child_id}",
    responses={202: {"model": DeletionStatus}},
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a child and their platform records (owner only)",
)
async def delete_child(child_id: uuid.UUID, db: DB, user: CurrentUser, paths: Registry):
    if await service.delete(db, user, child_id, paths):
        return Response(status_code=204)
    return JSONResponse({"child_id": str(child_id), "status": "pending"}, status_code=202)


@router.get("/{child_id}/sessions", response_model=SessionPage, tags=["Sessions"])
async def child_sessions(
    child_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
    path: PathName | None = None,
    status_: Literal["active", "completed", "cancelled", "expired"] | None = Query(None, alias="status"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    items, total = await sessions_service.list_for_child(
        db, user, child_id, path=path, status=status_, limit=limit, offset=offset
    )
    return SessionPage(total=total, limit=limit, offset=offset, items=items)


@router.get("/{child_id}/results", response_model=ResultPage, tags=["Results and progress"])
async def child_results(
    child_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
    path: PathName | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    return await results_service.list_for_child(db, user, child_id, path=path, limit=limit, offset=offset)


@router.get("/{child_id}/progress", response_model=ChildProgress, tags=["Results and progress"])
async def child_progress(child_id: uuid.UUID, db: DB, user: CurrentUser, paths: Registry):
    return await progress_service.child_progress(db, user, child_id, paths.skills)


@router.get("/{child_id}/recommendations", response_model=Recommendations)
async def recommendations(
    child_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
    paths: Registry,
    request: Request,
    top_k: int = Query(5, ge=1, le=20),
):
    if set(request.query_params) - {"top_k"} or await request.body():
        from ....core.exceptions import InvalidRequest

        raise InvalidRequest("Only top_k is supported.")
    batch = await recommendations_service.generate(
        db, user, child_id, paths, Generate(client_request_id=uuid.uuid4(), top_k=top_k), source="legacy_get",
    )
    return batch.result


@router.post("/{child_id}/recommendation-requests", response_model=Batch,
             responses={202: {"model": Batch}, 502: {"model": ErrorResponse}, 503: {"model": ErrorResponse},
                        504: {"model": ErrorResponse}})
async def generate_recommendations(
    child_id: uuid.UUID, body: Generate, db: DB, user: CurrentUser, paths: Registry, response: Response,
):
    batch = await recommendations_service.generate(db, user, child_id, paths, body)
    if batch.state == "processing":
        response.status_code = 202
    return batch


@router.get("/{child_id}/recommendation-requests", response_model=list[Batch])
async def recommendation_history(child_id: uuid.UUID, db: DB, user: CurrentUser,
                                 limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0)):
    return await recommendations_service.history(db, user, child_id, limit, offset)


@router.get("/{child_id}/recommendation-requests/{request_id}", response_model=Batch)
async def recommendation_details(child_id: uuid.UUID, request_id: uuid.UUID, db: DB, user: CurrentUser):
    return await recommendations_service.detail(db, user, child_id, request_id)


@router.post("/{child_id}/recommendations/{recommendation_id}/completion-feedback", response_model=Receipt,
             responses={201: {"model": Receipt}})
async def completion_feedback(child_id: uuid.UUID, recommendation_id: uuid.UUID, body: Complete,
                              db: DB, user: CurrentUser, paths: Registry, response: Response):
    receipt, created = await recommendations_service.complete(
        db, user, child_id, recommendation_id, body, paths.settings,
    )
    if created:
        response.status_code = 201
    return receipt


@router.post(
    "/{child_id}/paths/{path}/queries",
    response_model=QueryOut,
    tags=["Path queries"],
    responses={
        503: {"model": ErrorResponse, "description": "The Path service is unavailable"},
        504: {"model": ErrorResponse, "description": "The Path service timed out"},
    },
    summary="Ask a Path a read-only question about this child (nothing is stored)",
)
async def path_query(
    child_id: uuid.UUID, path: PathName, body: QueryIn, db: DB, user: CurrentUser, paths: Registry
):
    return await queries_service.run(db, paths, user, child_id, path, body)


def audio_activity(
    child_id: uuid.UUID,
    assessment_id: Annotated[int | None, Query(gt=0, lt=2**63)] = None,
    question_id: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
    story_id: Annotated[int | None, Query(gt=0, lt=2**63)] = None,
):
    params = {"child_id": str(child_id)}
    if story_id is not None and assessment_id is None and question_id is None:
        return {**params, "story_id": story_id}
    if story_id is None and assessment_id is not None and question_id:
        return {**params, "assessment_id": assessment_id, "question_id": question_id}
    raise InvalidRequest("Specify a story or one assessment question.")


AudioActivity = Annotated[dict, Depends(audio_activity)]
AUDIO_RESPONSES = {status: {"model": ErrorResponse} for status in (404, 409, 422, 502, 503, 504)}


@router.post(
    "/{child_id}/paths/path_1/listen",
    tags=["Path 1 audio"], response_class=Response,
    responses={**AUDIO_RESPONSES, 200: {"content": {"audio/wav": {}}}},
    summary="Listen to a stored story or question",
)
async def path1_listen(
    child_id: uuid.UUID, db: DB, user: CurrentUser, paths: Registry,
    activity: AudioActivity, part: Literal["story", "question"],
):
    await service.get_accessible(db, user, child_id)
    await db.commit()
    audio = await paths.get("path_1").listen({**activity, "part": part})
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.post(
    "/{child_id}/paths/path_1/transcribe",
    tags=["Path 1 audio"], response_model=Transcript,
    responses={**AUDIO_RESPONSES, 413: {"model": ErrorResponse}, 415: {"model": ErrorResponse}},
    openapi_extra={"requestBody": {"required": True, "content": {
        media: {"schema": {"type": "string", "format": "binary"}} for media in AUDIO_TYPES}}},
    summary="Transcribe a recording up to 60 seconds and 1 MiB",
)
async def path1_transcribe(
    child_id: uuid.UUID, request: Request, response: Response, db: DB, user: CurrentUser,
    paths: Registry, activity: AudioActivity,
):
    await service.get_accessible(db, user, child_id)
    await db.commit()
    media = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if media not in AUDIO_TYPES:
        raise AppError("Send binary WAV, M4A or WebM.", status_code=415, code="INVALID_AUDIO")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_RECORDING_BYTES:
            raise AppError("Recording exceeds 1 MiB.", status_code=413, code="REQUEST_TOO_LARGE")
        content.extend(chunk)
    result = await paths.get("path_1").transcribe(activity, bytes(content), media)
    response.headers["Cache-Control"] = "no-store"
    return result
