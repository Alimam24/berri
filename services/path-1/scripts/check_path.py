"""Local smoke test with real Qwen, Piper and Whisper. No Jev requests."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import create_app


def uid():
    return str(uuid4())


def main():
    with TemporaryDirectory() as temp:
        os.environ.update(PATH1_DATABASE=str(Path(temp) / "test.sqlite3"), JEV_API_KEY="",
                          BERRI_SERVICE_TOKEN=uid(), PATH1_OLLAMA_URL="http://127.0.0.1:11434")
        headers = {"Authorization": "Bearer " + os.environ["BERRI_SERVICE_TOKEN"]}
        with TestClient(create_app(), headers=headers) as c:
            child, session = uid(), uid()

            def execute(action, **fields):
                body = dict(request_id=uid(), child_id=child, session_id=session, metadata={},
                            input=dict(action=action, **fields))
                result = c.post("/v1/executions", json=body).raise_for_status().json()
                for _ in range(840):
                    if result["status"] != "processing":
                        break
                    sleep(.5)
                    result = c.get("/v1/executions/" + result["execution_id"]).raise_for_status().json()
                assert result["status"] == "completed", result.get("error")
                return result["result"]

            def speak(**params):
                params.update(child_id=child)
                for part in ("story", "question"):
                    audio = c.post("/v1/listen", params=dict(params, part=part)).raise_for_status()
                    assert audio.content.startswith(b"RIFF")
                transcript = c.post("/v1/transcribe", params=params, content=audio.content,
                                    headers={"Content-Type": "audio/wav"}).raise_for_status().json()
                assert transcript["text"].strip()
                print("Piper / Whisper:", transcript["text"])

            quiz = execute("start_assessment", skill_id="SK2")["output"]
            speak(assessment_id=quiz["id"], question_id=quiz["questions"][0]["id"])
            for q in quiz["questions"]:
                execute("save_answer", assessment_id=quiz["id"], question_id=q["id"], text="", skipped=True)
            result = execute("submit_assessment", assessment_id=quiz["id"])
            assert [item["score"] for item in result["progress"]] == [0, 0, 0]
            print("Quiz submitted: 3 independent zero scores")
            story = execute("new_story", skill_id="SK2")["output"]
            print("Qwen:", story["question"])
            speak(story_id=story["id"])
            execute("story_progress", story_id=story["id"])
            assert execute("new_story", skill_id="SK2")["output"]["id"] == story["id"]
            assert c.delete("/v1/children/" + child).status_code == 204
            print("PASS")


if __name__ == "__main__":
    main()
