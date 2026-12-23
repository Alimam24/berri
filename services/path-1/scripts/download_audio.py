"""Fetch only the selected English voice and CPU model into ignored local storage."""
from pathlib import Path
import httpx

root = Path(__file__).resolve().parents[1] / "models"
voice = "en_US-lessac-medium"


def fetch(repo, name, target):
    if target.is_file() and target.stat().st_size:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    url = f"https://huggingface.co/{repo}/resolve/main/{name}"
    with httpx.stream("GET", url, follow_redirects=True, timeout=120) as response:
        if response.status_code != 200:
            raise RuntimeError(f"{name}: HTTP {response.status_code}")
        with part.open("wb") as file:
            for chunk in response.iter_bytes():
                file.write(chunk)
    part.replace(target)
    print(target.name, target.stat().st_size, flush=True)


if __name__ == "__main__":
    for name in [voice + ".onnx.json", "MODEL_CARD", voice + ".onnx"]:
        fetch("rhasspy/piper-voices", "en/en_US/lessac/medium/" + name, root / name)
    for name in ["config.json", "tokenizer.json", "vocabulary.txt", "model.bin"]:
        fetch("Systran/faster-whisper-base.en", name, root / "base.en" / name)
