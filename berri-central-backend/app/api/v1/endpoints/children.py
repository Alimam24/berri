import uuid
from typing import Literal

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from ....modules.children import service
from ....modules.children.schemas import ChildCreate, ChildOut, ChildUpdate
from ....modules.progress import service as progress_service
from ....modules.queries import service as queries_service
from ....modules.queries.service import QueryIn, QueryOut
from ....modules.recommendations.service import Recommendations, recommend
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
    return await recommend(db, user, child_id, paths, top_k)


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
