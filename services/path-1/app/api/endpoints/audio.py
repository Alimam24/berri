"""Serve and transcribe audio for the active activity."""
import asyncio
from typing import Literal
from uuid import UUID

from fastapi import Request, Response

from app.core.errors import PathFailure
from app.modules.audio.service import MAX_BYTES, resolve
from app.schemas import ErrorResponse


async def run_audio(fn, data):
    try:
        return await asyncio.wait_for(asyncio.to_thread(fn, data), timeout=60)
    except PathFailure:
        raise
    except Exception as exc:
        raise PathFailure(503, "AUDIO_UNAVAILABLE", "Audio processing unavailable.") from exc


def register(router, database, audio, protected, errors):
    audio_errors = {**errors, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}}

    @router.post("/v1/listen", dependencies=protected, response_class=Response,
              responses={**audio_errors, 200: {"content": {"audio/wav": {}}}})
    async def listen(child_id: UUID, part: Literal["story", "question"],
                     assessment_id: int | None = None, question_id: str | None = None,
                     story_id: int | None = None):
        with database.transaction(False) as db:
            text = resolve(db, str(child_id), assessment_id, question_id, story_id)[part]
        return Response(await run_audio(audio.listen, text), media_type="audio/wav",
                        headers={"Cache-Control": "no-store"})

    formats = ("audio/wav", "audio/mp4", "audio/webm", "audio/x-m4a")

    @router.post("/v1/transcribe", dependencies=protected,
              responses={**audio_errors, 413: {"model": ErrorResponse}, 415: {"model": ErrorResponse}},
              openapi_extra={"requestBody": {"required": True, "content": {
                  kind: {"schema": {"type": "string", "format": "binary"}} for kind in formats}}})
    async def transcribe(request: Request, response: Response, child_id: UUID,
                         assessment_id: int | None = None, question_id: str | None = None,
                         story_id: int | None = None) -> dict[str, str]:
        with database.transaction(False) as db:
            resolve(db, str(child_id), assessment_id, question_id, story_id, recording=True)
        if request.headers.get("content-type", "").split(";")[0].lower() not in formats:
            raise PathFailure(415, "INVALID_AUDIO", "Send binary WAV, M4A or WebM.")
        data = bytearray()
        async for part in request.stream():
            if len(data) + len(part) > MAX_BYTES:
                raise PathFailure(413, "AUDIO_TOO_LARGE", "Recording exceeds 1 MiB.")
            data.extend(part)
        response.headers["Cache-Control"] = "no-store"
        return await run_audio(audio.transcribe, data)
