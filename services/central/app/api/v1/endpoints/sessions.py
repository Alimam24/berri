import uuid

from fastapi import APIRouter, BackgroundTasks, Request, Response, status

from ....modules.executions import service as executions_service
from ....modules.executions.schemas import ExecutionCreate, ExecutionOut
from ....modules.sessions import lifecycle, service
from ....modules.sessions.schemas import SessionCreate, SessionOut, SessionUpdate
from ....schemas.common import ERROR_RESPONSES, ErrorResponse
from ...deps import DB, CurrentUser, Registry, SettingsDep

router = APIRouter(prefix="/sessions", tags=["Sessions"], responses=ERROR_RESPONSES)

PATH_ERRORS = {
    409: {"model": ErrorResponse, "description": "Conflict (session ended, or request_id reused)"},
    502: {"model": ErrorResponse, "description": "The Path failed or answered incorrectly"},
    503: {"model": ErrorResponse, "description": "The Path service is unavailable"},
    504: {"model": ErrorResponse, "description": "The Path service timed out"},
}


def _schedule(background: BackgroundTasks, request: Request, events) -> None:
    for event in events:
        background.add_task(lifecycle.deliver, request.app.state, event.id)


@router.post("", response_model=SessionOut, status_code=status.HTTP_201_CREATED,
             responses={200: {"model": SessionOut, "description": "An active session was resumed"}, **PATH_ERRORS},
             summary="Start an activity session, or resume the child's active one in this Path")
async def start_session(body: SessionCreate, request: Request, response: Response, background: BackgroundTasks,
                        db: DB, user: CurrentUser, settings: SettingsDep, paths: Registry):
    out, events = await service.start_or_resume(db, settings, paths, user, body)
    if out.resumed:
        response.status_code = status.HTTP_200_OK
    _schedule(background, request, events)
    return out


@router.get("/{session_id}", response_model=SessionOut)
async def get_session(session_id: uuid.UUID, db: DB, user: CurrentUser):
    return service.to_out(await service.get_accessible_session(db, user, session_id))


@router.patch("/{session_id}", response_model=SessionOut, responses=PATH_ERRORS,
              summary="Complete or cancel a session, or send a heartbeat (no status)")
async def update_session(session_id: uuid.UUID, body: SessionUpdate, request: Request, background: BackgroundTasks,
                         db: DB, user: CurrentUser):
    out, events = await service.update(db, user, session_id, body,request.app.state.settings)
    _schedule(background, request, events)
    return out


@router.post("/{session_id}/executions", response_model=ExecutionOut, status_code=status.HTTP_201_CREATED,
             responses={200: {"model": ExecutionOut, "description": "Same request_id: the existing execution"},
                        **PATH_ERRORS},
             tags=["Executions"], summary="Run an activity step in the session's Path")
async def create_execution(session_id: uuid.UUID, body: ExecutionCreate, response: Response,
                           db: DB, user: CurrentUser, paths: Registry):
    out, created = await executions_service.create(db, paths, user, session_id, body)
    if not created:
        response.status_code = status.HTTP_200_OK
    return out
