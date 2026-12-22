"""Exercise access control and one-shot binary forwarding."""
from fastapi import Request, Response

from tests.conftest import assert_error


async def test_path1_audio_forwards_once_and_keeps_activity_checks(make_api, mock_paths):
    downstream = mock_paths["path_1"]
    calls = []

    @downstream.post("/v1/listen")
    async def listen(request: Request):
        calls.append((request.url.path, dict(request.query_params), request.headers["authorization"]))
        return Response(b"RIFF-test-WAVE", media_type="audio/wav")

    @downstream.post("/v1/transcribe")
    async def transcribe(request: Request):
        calls.append((request.url.path, request.headers["content-type"], await request.body()))
        return Response('{"error":{"code":"NO_SPEECH","message":"Please record again."}}',
                        status_code=422, media_type="application/json")

    api = await make_api()
    owner, other = await api.register(), await api.register()
    child = (await owner.add_child())["id"]
    audio = f"/api/v1/children/{child}/paths/path_1"
    activity = {"assessment_id": 3, "question_id": "SK1-C1-Q1"}
    listen_params = {**activity, "part": "story"}
    assert_error(await other.post(audio + "/listen", params=listen_params), 404, "NOT_FOUND")
    assert_error(await api.post(audio + "/listen", params=listen_params), 401, "UNAUTHORIZED")
    assert_error(await owner.post(audio + "/listen", params={**listen_params, "story_id": 15}),
                 422, "INVALID_REQUEST")
    assert calls == []

    response = await owner.post(audio + "/listen", params=listen_params)
    assert response.content == b"RIFF-test-WAVE"
    assert response.headers["content-type"] == "audio/wav"
    assert response.headers["cache-control"] == "no-store"
    assert calls[0] == ("/v1/listen", {"child_id": child, "part": "story", "assessment_id": "3",
                                      "question_id": "SK1-C1-Q1"}, "Bearer path-1-token")

    binary = b"recorded bytes"
    assert_error(await owner.post(audio + "/transcribe", params=activity, content=binary,
                                  headers={"content-type": "audio/ogg"}), 415, "INVALID_AUDIO")
    assert_error(await owner.post(audio + "/transcribe", params=activity, content=b"x" * (1024 * 1024 + 1),
                                  headers={"content-type": "audio/wav"}), 413, "REQUEST_TOO_LARGE")
    assert_error(await owner.post(audio + "/transcribe", params=activity, content=binary,
                                  headers={"content-type": "audio/x-m4a"}), 422, "INVALID_AUDIO")
    assert calls[1:] == [("/v1/transcribe", "audio/x-m4a", binary)]
