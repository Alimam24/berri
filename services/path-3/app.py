import hmac
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.security import HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException

from adapter import Catalogue

logger = logging.getLogger("uvicorn.error.berri.path_3")
bearer = HTTPBearer(auto_error=False, scheme_name="serviceToken")
Score = Annotated[float, Field(strict=True, ge=0, le=100, allow_inf_nan=False)]
Weight = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]
ActivityID = Annotated[str, Field(pattern=r"^ACT[0-9]{3}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ChildProfile(Strict):
    age_years: int | None = Field(None, strict=True, ge=1, le=17)


class Params(Strict):
    skill_scores: dict[str, Score] = Field(max_length=7)
    top_k: int = Field(5, strict=True, ge=1, le=20)
    excluded_activity_ids: list[ActivityID] = Field(default_factory=list, max_length=100)


class Query(Strict):
    request_id: UUID
    child_id: UUID
    child_profile: ChildProfile = Field(default_factory=ChildProfile)
    query: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    params: Params


class Details(Strict):
    parent_instructions: str = Field(min_length=1)
    target_age_min: int = Field(ge=1, le=17)
    target_age_max: int = Field(ge=1, le=17)
    difficulty: Literal["Easy", "Medium", "Hard"]
    estimated_duration_min: int = Field(gt=0)
    required_materials: str
    category: str
    setting: str
    number_of_participants: str
    safety_notes: str
    source_name: str
    source_url_or_reference: str
    adaptation_notes: str


class Activity(Strict):
    activity_id: ActivityID
    title: str = Field(min_length=1)
    description: str | None
    score: Weight = Field(gt=0)
    targeted_skills: list[str] = Field(min_length=1)
    reason: str = Field(min_length=1)
    details: Details


class Recommendations(Strict):
    status: Literal["ok", "no_positive_gaps", "no_matching_activities", "insufficient_assessment_data", "missing_age"]
    target_score: Score = Field(gt=0)
    assessed_skill_ids: list[str]
    skill_gaps: dict[str, Weight]
    recommendations: list[Activity]


class QueryResponse(Strict):
    request_id: UUID
    result: Recommendations


class SessionEvent(Strict):
    event_id: UUID
    event: str = Field(min_length=1)
    session_id: UUID
    child_id: UUID
    challenge_id: str | None = Field(None, max_length=64)
    occurred_at: AwareDatetime
    metadata: dict = Field(default_factory=dict)


class Error(Strict):
    code: str
    message: str
    details: None
    request_id: UUID


class ErrorResponse(Strict):
    error: Error


class ServiceError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def authorize(request: Request, credentials=Depends(bearer)):
    if not hmac.compare_digest(request.headers.get("Authorization", "").encode(), request.app.state.authorization):
        raise ServiceError(401, "UNAUTHORIZED", "Missing or invalid service token.")


class BoundedRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def bounded(request):
            if request.method != "POST":
                return await handler(request)
            authorize(request)
            raw = bytearray()
            async for chunk in request.stream():
                if len(raw) + len(chunk) > 1024 * 1024:
                    raise ServiceError(413, "REQUEST_TOO_LARGE", "The request exceeds 1 MiB.")
                raw.extend(chunk)

            async def receive():
                return {"type": "http.request", "body": bytes(raw)}

            return await handler(Request(request.scope, receive))

        return bounded


def trace_id(value):
    try:
        return str(UUID(value)) if value else str(uuid4())
    except ValueError:
        return str(uuid4())


def error_response(request, status, code, message):
    return JSONResponse(
        status_code=status,
        headers={"WWW-Authenticate": "Bearer"} if status == 401 else None,
        content={"error": {"code": code, "message": message, "details": None, "request_id": request.state.request_id}},
    )


def create_app():
    @asynccontextmanager
    async def lifespan(api):
        token = os.environ.get("BERRI_SERVICE_TOKEN", "").strip()
        production = os.environ.get("BERRI_ENVIRONMENT") == "production"
        if not token or production and (len(token) < 32 or len(set(token)) < 12 or "change-me" in token.lower()):
            raise RuntimeError("Configure the Central-to-Path 3 service token.")
        target = float(os.environ.get("RECOMMENDER_TARGET_SCORE", "80"))
        if not 0 < target <= 100:
            raise ValueError("RECOMMENDER_TARGET_SCORE must be in (0, 100].")
        registry = Path(os.environ.get(
            "SKILL_REGISTRY_FILE", Path(__file__).resolve().parent.parent / "central/contracts/skill-registry.json"
        ))
        api.state.catalogue = Catalogue(registry)
        api.state.authorization = f"Bearer {token}".encode()
        api.state.target = target
        yield

    api = FastAPI(title="Berri Path 3", version="1.0.0", lifespan=lifespan)
    errors = {status: {"model": ErrorResponse} for status in (401, 413, 422, 500)}
    traces = [{"name": h, "in": "header", "schema": {"type": "string", "format": "uuid"}}
              for h in ("X-Request-ID", "X-Correlation-ID")]
    router = APIRouter(prefix="/v1", dependencies=[Depends(authorize)], route_class=BoundedRoute,
                       responses=errors)

    @api.middleware("http")
    async def trace(request, call_next):
        request.state.request_id = trace_id(request.headers.get("X-Request-ID"))
        correlation = trace_id(request.headers.get("X-Correlation-ID"))
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("Path 3 request failed")
            response = error_response(request, 500, "INTERNAL_ERROR", "The request could not be processed.")
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Correlation-ID"] = correlation
        logger.info("path_3 method=%s route=%s request_id=%s correlation_id=%s status=%s",
                    request.method, getattr(request.scope.get("route"), "path", "unmatched"),
                    request.state.request_id, correlation, response.status_code)
        return response

    @api.exception_handler(ServiceError)
    async def service_error(request, error):
        return error_response(request, error.status, error.code, error.message)

    @api.exception_handler(RequestValidationError)
    async def validation(request, error):
        return error_response(request, 422, "INVALID_REQUEST", "The request is invalid.")

    @api.exception_handler(HTTPException)
    async def http_error(request, error):
        return error_response(request, error.status_code, "NOT_FOUND" if error.status_code == 404 else "INVALID_REQUEST",
                              "The requested operation is unavailable.")

    @api.get("/health")
    def health():
        return {"status": "ok", "path": "path_3"}

    @router.post("/queries", response_model=QueryResponse, responses={404: {"model": ErrorResponse}},
                 openapi_extra={"parameters": traces})
    def query(body: Query, request: Request):
        if body.query != "recommend_activities":
            raise ServiceError(404, "NOT_FOUND", "Unknown Path 3 query.")
        if request.headers.get("X-Request-ID") and str(body.request_id) != request.state.request_id:
            raise ServiceError(422, "INVALID_REQUEST", "The request IDs disagree.")
        p = body.params
        try:
            result = request.app.state.catalogue.recommend(
                p.skill_scores, body.child_profile.age_years, p.top_k, p.excluded_activity_ids, request.app.state.target,
            )
        except ValueError as error:
            raise ServiceError(422, "INVALID_REQUEST", str(error)) from error
        return {"request_id": body.request_id, "result": result}

    @router.post("/executions", status_code=422, response_model=ErrorResponse, openapi_extra={"parameters": traces})
    def execute():
        raise ServiceError(422, "UNSUPPORTED_OPERATION", "Path 3 supports read-only recommendations.")

    @router.get("/executions/{execution_id}", status_code=404, response_model=ErrorResponse,
                openapi_extra={"parameters": traces})
    def poll(execution_id: str):
        raise ServiceError(404, "NOT_FOUND", "Execution not found.")

    @router.post("/session-events", status_code=202, openapi_extra={"parameters": traces})
    def session_event(body: SessionEvent):
        return {"received": True}

    @router.delete("/children/{child_id}", status_code=204, openapi_extra={"parameters": traces})
    def erase(child_id: UUID):
        return Response(status_code=204)

    api.include_router(router)
    return api


app = create_app()
