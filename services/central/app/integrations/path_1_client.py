"""Path 1 transport for social skills, stories, and activity audio."""
import httpx
from pydantic import BaseModel, Field, ValidationError

from ..core.exceptions import AppError, PathInvalidResponse, PathServiceTimeout, PathServiceUnavailable
from .base_client import PathClient

AUDIO_TYPES = ("audio/wav", "audio/mp4", "audio/webm", "audio/x-m4a")
MAX_RECORDING_BYTES = 1024 * 1024
# Path 1 allows 60 seconds for inference. Leave room for transport and scheduling.
AUDIO_READ_TIMEOUT = 70


class Transcript(BaseModel):
    text: str = Field(min_length=1)


class Path1Client(PathClient):
    path = "path_1"
    display_name = "Stories and skills"

    async def _audio(self, endpoint, params, *, content=None, media_type=None):
        if not self.configured:
            raise PathServiceUnavailable("Stories and skills is not available right now.")
        headers = self._headers()
        if media_type:
            headers["Content-Type"] = media_type
        try:
            response = await self._client.post(
                endpoint, params=params, headers=headers, content=content,
                timeout=httpx.Timeout(AUDIO_READ_TIMEOUT, connect=self._client.timeout.connect),
            )
        except httpx.TimeoutException:
            raise PathServiceTimeout("Audio processing took too long.") from None
        except httpx.TransportError:
            raise PathServiceUnavailable("Audio processing is unavailable.") from None
        self._refuse_bad_credentials(response)
        if response.status_code in (404, 409, 413, 415, 422, 503):
            safe_messages = {
                404: "Activity not found.",
                409: "This activity is no longer recording an answer.",
                413: "Record up to 60 seconds and 1 MiB.",
                415: "Send binary WAV, M4A or WebM.",
                422: "Please record again.",
                503: "Audio processing is unavailable.",
            }
            codes = {
                404: "NOT_FOUND", 409: "CONFLICT", 413: "REQUEST_TOO_LARGE",
                415: "INVALID_AUDIO", 422: "INVALID_AUDIO", 503: "PATH_SERVICE_UNAVAILABLE",
            }
            status = response.status_code
            raise AppError(safe_messages[status], status_code=status, code=codes[status])
        if response.status_code != 200:
            raise PathInvalidResponse("The audio service returned an unexpected response.")
        return response

    async def listen(self, params):
        response = await self._audio("/v1/listen", params)
        if response.headers.get("content-type", "").split(";")[0] != "audio/wav":
            raise PathInvalidResponse("The audio service did not return WAV audio.")
        return response.content

    async def transcribe(self, params, content, media_type):
        response = await self._audio("/v1/transcribe", params, content=content, media_type=media_type)
        if response.headers.get("content-type", "").split(";")[0] != "application/json":
            raise PathInvalidResponse("The audio service did not return a transcript.")
        try:
            return Transcript.model_validate_json(response.content)
        except ValidationError:
            raise PathInvalidResponse("The audio service sent an unreadable transcript.") from None
