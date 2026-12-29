import hashlib
import hmac
import json
import logging
import os
import re
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Event, Thread
from time import perf_counter
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.security import HTTPBearer
from filelock import FileLock, Timeout
from starlette.exceptions import HTTPException as StarletteHTTPException

from drawings import DrawingError, clean_strokes, ink_length, inspect_image, render_strokes
from schemas import (
    Acknowledgement, CompletionInput, ErrorResponse, Execution, ExecutionResult, HealthStatus, Query,
    QueryResponse, SessionEvent,
)
from store import PathError, Store


ROOT = Path(__file__).resolve().parent
MAX_REQUEST_BYTES = 1024 * 1024
OUTCOMES = {"correct", "partially_correct", "incorrect"}
KNOWN_EVENTS = {"session.created", "session.resumed", "session.completed", "session.cancelled", "session.expired"}
ERRORS = {status: {"model": ErrorResponse} for status in (401, 404, 409, 413, 422, 500, 503)}
bearer = HTTPBearer(auto_error=False, scheme_name="serviceToken")
logger = logging.getLogger("uvicorn.error.berri.path_2")


def load_model():
    from model import DrawingModel

    checkpoint = os.environ.get("BERRI_PATH2_CHECKPOINT")
    if not checkpoint:
        raise RuntimeError("Set BERRI_PATH2_CHECKPOINT to the Kaggle best checkpoint directory")
    return DrawingModel(ROOT / "training/config.yaml", Path(checkpoint),
                        os.environ.get("BERRI_PATH2_PLACEMENT", "cuda"))


def read_catalog():
    items = json.loads((ROOT / "contracts/path-2-challenges.json").read_text(encoding="utf-8"))["challenges"]
    for field in ("id", "central_id", "sort_order"):
        if len({item[field] for item in items}) != len(items) or not items:
            raise ValueError(f"Challenge catalogue has invalid {field} values")
    return sorted(items, key=lambda item: item["sort_order"])


def assessment_objective():
    objective = os.environ.get("BERRI_PATH2_SKILL_OBJECTIVE", "").strip()
    if not objective:
        return None
    if not re.fullmatch(r"skill\.[a-z][a-z0-9_]{0,93}", objective):
        raise RuntimeError("Invalid BERRI_PATH2_SKILL_OBJECTIVE")
    registry = Path(os.environ.get("BERRI_PATH2_SKILL_REGISTRY_FILE", "contracts/skill-registry.json"))
    try:
        skills = json.loads(registry.read_bytes())["skills"]
        objective_lists = [skill["source_objectives"] for skill in skills]
        if any(not isinstance(objectives, list) for objectives in objective_lists):
            raise ValueError("Invalid source_objectives list")
        matches = sum(objectives.count(objective) for objectives in objective_lists)
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise RuntimeError("Path 2 requires the approved skill registry when scoring is enabled") from error
    if matches != 1:
        raise RuntimeError("The Path 2 skill objective must appear exactly once in the approved skill registry")
    return objective


def inference_worker(store, model, stop, wake, retention_days):
    challenges = {entry["id"]: entry for entry in store.catalog}
    next_cleanup = 0
    while not stop.is_set():
        try:
            if retention_days and perf_counter() >= next_cleanup:
                store.expire_inactive(retention_days)
                next_cleanup = perf_counter() + 3600
            job = store.claim() if model is not None else None
        except sqlite3.OperationalError:
            logger.warning("job_store_unavailable")
            stop.wait(1)
            continue
        if job is None:
            wake.wait(0.5)
            wake.clear()
            continue
        challenge = challenges[job["challenge"]]
        try:
            with inspect_image(job["image"]) as image:
                label = model.classify(image, challenge["id"], challenge["title"], challenge["instruction"])
            outcome = "_".join(label.casefold().split())
            if outcome not in OUTCOMES:
                raise ValueError("Unexpected classifier label")
        except Exception:
            logger.error("drawing_evaluation_failed execution_id=%s request_id=%s", job["id"], job["request_id"])
            outcome = None
        while True:
            try:
                store.finish(job, outcome)
                break
            except sqlite3.OperationalError:
                logger.warning("job_result_store_unavailable execution_id=%s", job["id"])
                if stop.wait(1):
                    return


def error_response(request, status, code, message):
    request.state.failure_code = code
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    return JSONResponse(status_code=status, headers=headers, content={"error": {
        "code": code, "message": message, "details": None,
        "request_id": getattr(request.state, "request_id", None) or request.state.trace_request_id,
    }})


def authorize(request: Request, credentials=Depends(bearer)):
    authorization = request.headers.get("Authorization", "").encode()
    if not hmac.compare_digest(authorization, request.app.state.authorization):
        raise PathError(401, "UNAUTHORIZED", "Missing or invalid service token.")


class BoundedJSONRoute(APIRoute):
    def get_route_handler(self):
        route_handler = super().get_route_handler()

        async def bounded(request):
            if request.method != "POST":
                return await route_handler(request)
            authorize(request, None)
            raw = bytearray()
            async for chunk in request.stream():
                if len(raw) + len(chunk) > MAX_REQUEST_BYTES:
                    raise PathError(413, "REQUEST_TOO_LARGE", "The request exceeds 1 MiB.")
                raw.extend(chunk)

            async def receive_body():
                return {"type": "http.request", "body": bytes(raw), "more_body": False}

            return await route_handler(Request(request.scope, receive_body))

        return bounded


def prepare_submission(body, challenge, scenes, min_ink):
    try:
        strokes = clean_strokes(body.input.strokes)
        if ink_length(strokes) < min_ink:
            raise PathError(422, "blank_drawing", "Draw your idea first!")
    except DrawingError as error:
        raise PathError(422, error.code, str(error)) from error
    try:
        return render_strokes(scenes / challenge["asset_key"], strokes), strokes
    except (OSError, DrawingError) as error:
        raise PathError(503, "SERVICE_UNAVAILABLE", "The challenge scene is unavailable.") from error


def execute_request(store, body, scenes, min_ink, available):
    request_id = str(body.request_id)
    child, session = str(body.child_id), str(body.session_id)
    challenge_id = body.input.challenge_id
    input_data = body.input.model_dump(mode="json")
    # Existing attempts must retain their fingerprints across this upgrade.
    replay = input_data.pop("replay", False)
    if replay:
        input_data["replay"] = True
    payload = {"child": child, "session": session, "challenge": body.challenge_id,
               "input": input_data, "metadata": body.metadata}
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
    legacy_payload = {**payload, "challenge": challenge_id}
    legacy_fingerprint = hashlib.sha256(json.dumps(legacy_payload, sort_keys=True).encode()).hexdigest()
    fingerprints = (fingerprint, legacy_fingerprint)
    with store.connect() as db:
        prior = store.existing(db, request_id, *fingerprints)
    if prior is not None:
        return prior
    challenge = next((item for item in store.catalog if item["id"] == challenge_id), None)
    if challenge is None:
        raise PathError(404, "challenge_not_supported", "The challenge is unavailable in Path 2.")
    if body.challenge_id is not None and body.challenge_id != challenge["central_id"]:
        raise PathError(422, "INVALID_REQUEST", "The two challenge IDs disagree.")
    submission = None
    if not isinstance(body.input, CompletionInput):
        if not available:
            raise PathError(503, "SERVICE_UNAVAILABLE", "The drawing model is unavailable.")
        submission = prepare_submission(body, challenge, scenes, min_ink)
    return store.execute(request_id, child, session, challenge_id, fingerprints, submission, replay=replay)


def trace_id(value):
    try:
        return str(UUID(value)) if value else str(uuid4())
    except ValueError:
        return str(uuid4())


def create_app(model_loader=load_model):
    environment = os.environ.get("BERRI_ENVIRONMENT", "development").lower()
    production = environment == "production"

    @asynccontextmanager
    async def lifespan(api):
        if environment not in {"development", "test", "production"}:
            raise RuntimeError("BERRI_ENVIRONMENT must be development, test, or production")
        token = os.environ.get("BERRI_SERVICE_TOKEN", "").strip()
        if not token:
            raise RuntimeError("Set BERRI_SERVICE_TOKEN to the Central Backend's Path 2 token")
        if production and (len(token) < 32 or len(set(token)) < 12 or
                           re.search(r"placeholder|replace|change.?me|example", token, re.IGNORECASE)):
            raise RuntimeError("Configure a high-entropy BERRI_SERVICE_TOKEN in production")
        logger.setLevel(os.environ.get("LOG_LEVEL", "INFO").upper())
        api.state.authorization = f"Bearer {token}".encode()
        filename = Path(os.environ.get("BERRI_PATH2_DB", "data/path2.sqlite3")).resolve()
        scene_dir = os.environ.get("BERRI_PATH2_SCENES")
        api.state.scenes = Path(scene_dir) if scene_dir else ROOT / "scenes"
        api.state.min_ink = int(os.environ.get("BERRI_BLANK_MIN_INK", "40"))
        promote_after = int(os.environ.get("BERRI_PROMOTE_AFTER", "3"))
        retention_days = int(os.environ.get("BERRI_PATH2_RETENTION_DAYS", "0"))
        if api.state.min_ink < 1 or promote_after < 1:
            raise ValueError("Drawing thresholds must be positive integers")
        if retention_days < 0 or (production and retention_days == 0):
            raise ValueError("Set a positive BERRI_PATH2_RETENTION_DAYS in production")
        filename.parent.mkdir(parents=True, exist_ok=True)
        lock = FileLock(f"{filename}.lock", timeout=0)
        try:
            lock.acquire()
        except Timeout as error:
            raise RuntimeError("Another Path 2 process is already using this database") from error
        try:
            await start_service(api, filename, promote_after, retention_days, model_loader)
            try:
                yield
            finally:
                api.state.stop.set()
                api.state.wake.set()
                await run_in_threadpool(api.state.worker.join)
        finally:
            lock.release()

    async def start_service(api, filename, promote_after, retention_days, loader):
        catalogue = read_catalog()
        api.state.store = Store(filename, catalogue, promote_after, assessment_objective())
        model = None
        try:
            for entry in catalogue:
                with inspect_image((api.state.scenes / entry["asset_key"]).read_bytes()):
                    pass
            model = await run_in_threadpool(loader)
        except Exception:
            logger.exception("drawing_model_not_ready")
        api.state.model_ready = model is not None
        stop, wake = Event(), Event()
        api.state.stop = stop
        api.state.wake = wake
        worker = Thread(target=inference_worker, args=(api.state.store, model, stop, wake, retention_days), daemon=True)
        worker.start()
        api.state.worker = worker

    api = FastAPI(title="Berri Path 2", version="1.0.0", lifespan=lifespan,
                  docs_url=None if production else "/docs",
                  openapi_url=None if production else "/openapi.json", redoc_url=None)
    router = APIRouter(prefix="/v1", route_class=BoundedJSONRoute, dependencies=[Depends(authorize)])

    @api.middleware("http")
    async def trace(request, call_next):
        started = perf_counter()
        request.state.trace_request_id = trace_id(request.headers.get("X-Request-ID"))
        correlation = trace_id(request.headers.get("X-Correlation-ID"))
        try:
            response = await call_next(request)
        except sqlite3.OperationalError:
            response = error_response(request, 503, "SERVICE_UNAVAILABLE", "Path 2 storage is temporarily unavailable.")
        except Exception:
            response = error_response(request, 500, "INTERNAL_ERROR", "The request could not be processed.")
        response.headers["X-Request-ID"] = request.state.trace_request_id
        response.headers["X-Correlation-ID"] = correlation
        route = request.scope.get("route")
        logger.info("service=path_2 route=%s request_id=%s correlation_id=%s status=%d duration_ms=%.1f failure_code=%s",
                    getattr(route, "path", "unmatched"), request.state.trace_request_id, correlation,
                    response.status_code, (perf_counter() - started) * 1000,
                    getattr(request.state, "failure_code", None))
        return response

    @api.exception_handler(PathError)
    async def path_error(request, error):
        return error_response(request, error.status, error.code, error.message)

    @api.exception_handler(RequestValidationError)
    async def validation_error(request, error):
        if isinstance(error.body, dict):
            original = error.body.get("request_id")
            try:
                request.state.request_id = str(UUID(original)) if isinstance(original, str) else None
            except ValueError:
                pass
        for failure in error.errors():
            if failure["type"] == "union_tag_invalid" and failure["loc"] == ("body", "input"):
                return error_response(request, 422, "UNSUPPORTED_OPERATION", "Unknown Path 2 action.")
        return error_response(request, 422, "INVALID_REQUEST", "The request is invalid.")

    @api.exception_handler(StarletteHTTPException)
    async def http_error(request, error):
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(error.status_code, "HTTP_ERROR")
        response = error_response(request, error.status_code, code, "The requested operation is unavailable.")
        response.headers.update(error.headers or {})
        return response

    @api.get("/health", response_model=HealthStatus)
    def health():
        return {"status": "ok", "path": "path_2"}

    @api.get("/ready", response_model=HealthStatus, dependencies=[Depends(authorize)],
             responses={code: ERRORS[code] for code in (401, 503)})
    def ready(request: Request):
        state = request.app.state
        if not state.model_ready or not state.worker.is_alive():
            raise PathError(503, "SERVICE_UNAVAILABLE", "The drawing worker is unavailable.")
        with state.store.connect() as db:
            db.execute("SELECT 1 FROM executions LIMIT 1").fetchone()
        return {"status": "ok", "path": "path_2"}

    @router.post("/executions", response_model=ExecutionResult,
                 responses={202: {"model": ExecutionResult, "description": "Evaluation queued or running"}, **ERRORS})
    def execute(body: Execution, request: Request, response: Response):
        request.state.request_id = str(body.request_id)
        state = request.app.state
        available = state.model_ready and state.worker.is_alive()
        result = execute_request(state.store, body, state.scenes, state.min_ink, available)
        if result["status"] in ("accepted", "processing"):
            state.wake.set()
            response.status_code = 202
        return result

    @router.get("/executions/{execution_id}", response_model=ExecutionResult,
                responses={code: ERRORS[code] for code in (401, 404, 422, 500, 503)})
    def get_execution(execution_id: UUID, request: Request):
        store = request.app.state.store
        with store.connect() as db:
            row = db.execute("SELECT * FROM executions WHERE id=?", (str(execution_id),)).fetchone()
            if row is None:
                raise PathError(404, "NOT_FOUND", "Execution not found.")
            return store.response(row)

    @router.post("/queries", response_model=QueryResponse,
                 responses={code: ERRORS[code] for code in (401, 404, 413, 422, 500, 503)})
    def query(body: Query, request: Request):
        request.state.request_id = str(body.request_id)
        store = request.app.state.store
        handler = {"current": store.current, "progress": store.progress}.get(body.query)
        if handler is None:
            raise PathError(404, "NOT_FOUND", "Unknown Path 2 query.")
        if body.params:
            raise PathError(422, "INVALID_REQUEST", "This query takes no parameters.")
        with store.connect() as db:
            return {"request_id": str(body.request_id), "result": handler(db, str(body.child_id))}

    @router.post("/session-events", status_code=202, response_model=Acknowledgement,
                 responses={code: ERRORS[code] for code in (401, 413, 422, 500)})
    def session_event(body: SessionEvent):
        if body.event not in KNOWN_EVENTS:
            logger.info("session_event_ignored event_id=%s", body.event_id)
        return {"received": True}

    @router.delete("/children/{child_id}", status_code=204,
                   responses={code: ERRORS[code] for code in (401, 422, 500, 503)})
    def erase(child_id: UUID, request: Request):
        request.app.state.store.erase(str(child_id))
        return Response(status_code=204)

    api.include_router(router)
    return api


app = create_app()
