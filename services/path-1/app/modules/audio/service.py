"""Audio for a server-resolved activity only. No raw audio on disk."""
from io import BytesIO
import json
from threading import Lock
import wave

from app.core.config import SERVICE_ROOT
from app.core.errors import PathFailure, require
from app.database.sqlite import owned

MODELS = SERVICE_ROOT / "models"
MAX_BYTES = 1024 * 1024
MAX_SECONDS = 60


def resolve(db, child, assessment_id, question_id, story_id, recording=False):
    if story_id is not None and assessment_id is None and question_id is None:
        row = owned(db, "stories", child, story_id)
        if recording:
            require(row["answer"] is None)
        return row
    if assessment_id is not None and question_id and story_id is None:
        quiz = owned(db, "quizzes", child, assessment_id)
        for i, row in enumerate(json.loads(quiz["questions"])):
            if row["id"] == question_id:
                require(i == len(json.loads(quiz["answers"])), "Question not active.")
                return row
    raise PathFailure(422, "INVALID_INPUT", "Specify one valid activity.")


def decode(data):
    import av
    import numpy as np
    # Limit the demuxer to standalone audio containers. Never accept playlists/URLs.
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
        fmt = "wav"
    elif data[4:8] == b"ftyp":
        fmt = "mov"
    elif data.startswith(bytes.fromhex("1a45dfa3")):
        fmt = "matroska"
    else:
        raise PathFailure(415, "INVALID_AUDIO", "Expected WAV, M4A or WebM.")
    try:
        samples = []
        size = 0
        with av.open(BytesIO(data), format=fmt) as container:
            resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
            for frame in container.decode(audio=0):
                for chunk in resampler.resample(frame):
                    size += chunk.samples
                    if size > 16000 * MAX_SECONDS:
                        raise PathFailure(413, "AUDIO_TOO_LONG", "Record up to 60 seconds.")
                    samples.append(chunk.to_ndarray().reshape(-1))
        if samples:
            audio = np.concatenate(samples).astype(np.float32) / 32768
            if np.max(np.abs(audio)) > 0.003:
                return audio
    except (ValueError, IndexError, av.error.FFmpegError) as exc:
        raise PathFailure(422, "INVALID_AUDIO", "Please record again.") from exc
    raise PathFailure(422, "NO_SPEECH", "Please record again.")


class Audio:
    def __init__(self):
        self.voice = self.whisper = None
        self.lock = Lock()

    def listen(self, text):
        from piper_tts import PiperVoice
        with self.lock:
            if self.voice is None:
                self.voice = PiperVoice.load(str(MODELS / "en_US-lessac-medium.onnx"))
            output = BytesIO()
            with wave.open(output, "wb") as file:
                self.voice.synthesize_wav(text, file)
            return output.getvalue()

    def transcribe(self, data):
        from faster_whisper import WhisperModel
        with self.lock:
            audio = decode(data)
            if self.whisper is None:
                self.whisper = WhisperModel(str(MODELS / "base.en"), device="cpu",
                                            compute_type="int8", local_files_only=True)
            segments, _ = self.whisper.transcribe(audio, language="en", vad_filter=True)
            text = " ".join(s.text.strip() for s in segments if s.no_speech_prob < 0.6).strip()
            if not text:
                raise PathFailure(422, "NO_SPEECH", "No clear speech. Please record again.")
            return {"text": text}
