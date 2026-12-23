"""Offline context-budget checks using the tokenizer embedded in the Ollama GGUF."""

import json
import os
import struct
from functools import lru_cache
from pathlib import Path

from transformers.models.qwen2.tokenization_qwen2 import Qwen2Tokenizer


GGUF_TYPES = {
    0: "B",   # uint8
    1: "b",   # int8
    2: "H",   # uint16
    3: "h",   # int16
    4: "I",   # uint32
    5: "i",   # int32
    6: "f",   # float32
    7: "?",   # bool
    10: "Q",  # uint64
    11: "q",  # int64
    12: "d",  # float64
}
GGUF_STRING = 8
GGUF_ARRAY = 9


def _read_exact(file, size: int) -> bytes:
    value = file.read(size)
    if len(value) != size:
        raise ValueError("Unexpected end of GGUF metadata.")
    return value


def _read_scalar(file, value_type: int):
    if value_type not in GGUF_TYPES:
        raise ValueError(f"Unsupported GGUF metadata type: {value_type}")
    format_code = GGUF_TYPES[value_type]
    return struct.unpack("<" + format_code, _read_exact(file, struct.calcsize(format_code)))[0]


def _read_string(file) -> str:
    length = _read_scalar(file, 10)
    return _read_exact(file, length).decode("utf-8")


def _read_value(file, value_type: int):
    if value_type == GGUF_STRING:
        return _read_string(file)
    if value_type == GGUF_ARRAY:
        item_type = _read_scalar(file, 4)
        item_count = _read_scalar(file, 10)
        return [_read_value(file, item_type) for _ in range(item_count)]
    return _read_scalar(file, value_type)


def read_gguf_tokenizer_metadata(model_path: Path) -> dict:
    wanted = {
        "tokenizer.ggml.model",
        "tokenizer.ggml.pre",
        "tokenizer.ggml.tokens",
        "tokenizer.ggml.merges",
    }
    metadata = {}
    with Path(model_path).open("rb") as file:
        if _read_exact(file, 4) != b"GGUF":
            raise ValueError("Ollama model blob is not a GGUF file.")
        version = _read_scalar(file, 4)
        if version not in (2, 3):
            raise ValueError(f"Unsupported GGUF version: {version}")
        _read_scalar(file, 10)  # tensor count
        metadata_count = _read_scalar(file, 10)
        for _ in range(metadata_count):
            key = _read_string(file)
            value_type = _read_scalar(file, 4)
            value = _read_value(file, value_type)
            if key in wanted:
                metadata[key] = value

    missing = wanted - set(metadata)
    if missing:
        raise ValueError(f"GGUF tokenizer metadata is missing: {sorted(missing)}")
    return metadata


class MissingTokenizerFiles(ValueError):
    """Local tokenizer files are unavailable for preview."""


def find_ollama_model_blob(model_name: str) -> Path:
    if ":" in model_name:
        repository, tag = model_name.rsplit(":", 1)
    else:
        repository, tag = model_name, "latest"
    models_root = Path(os.environ.get("OLLAMA_MODELS", Path.home() / ".ollama" / "models"))
    manifest_path = models_root / "manifests" / "registry.ollama.ai" / "library" / repository / tag
    if not manifest_path.exists():
        raise MissingTokenizerFiles(
            f"Cannot validate the context budget because the local Ollama manifest is missing: {manifest_path}"
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    model_layers = [
        layer for layer in manifest.get("layers", [])
        if layer.get("mediaType") == "application/vnd.ollama.image.model"
    ]
    if len(model_layers) != 1:
        raise ValueError(f"Expected exactly one Ollama model layer for {model_name}.")
    blob_name = model_layers[0]["digest"].replace(":", "-")
    blob_path = models_root / "blobs" / blob_name
    if not blob_path.exists():
        raise MissingTokenizerFiles(f"Cannot validate the context budget; model blob is missing: {blob_path}")
    return blob_path


@lru_cache(maxsize=4)
def load_ollama_tokenizer(model_name: str) -> Qwen2Tokenizer:
    metadata = read_gguf_tokenizer_metadata(find_ollama_model_blob(model_name))
    if metadata["tokenizer.ggml.model"] != "gpt2" or metadata["tokenizer.ggml.pre"] != "qwen2":
        raise ValueError(f"Unsupported tokenizer for context validation: {model_name}")
    tokens = metadata["tokenizer.ggml.tokens"]
    merges = [tuple(item.split(" ", 1)) for item in metadata["tokenizer.ggml.merges"]]
    tokenizer = Qwen2Tokenizer(
        vocab={token: index for index, token in enumerate(tokens)},
        merges=merges,
        additional_special_tokens=["<|im_start|>", "<|im_end|>"],
    )
    return tokenizer


def count_ollama_chat_tokens(prompt: str, model_name: str) -> int:
    tokenizer = load_ollama_tokenizer(model_name)
    rendered = f"<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n"
    return len(tokenizer.encode(rendered, add_special_tokens=False))


def validate_context_budget(prompt: str, model_name: str, options: dict) -> dict:
    context_window = options["num_ctx"]
    max_output_tokens = options["num_predict"]
    prompt_tokens = count_ollama_chat_tokens(prompt, model_name)
    total_reserved_tokens = prompt_tokens + max_output_tokens
    if total_reserved_tokens > context_window:
        raise ValueError(
            "Generation context budget exceeded: "
            f"prompt={prompt_tokens}, output_budget={max_output_tokens}, "
            f"context_window={context_window}. No content was truncated."
        )
    return {
        "preflight_prompt_tokens": prompt_tokens,
        "max_output_tokens": max_output_tokens,
        "context_window": context_window,
        "reserved_total_tokens": total_reserved_tokens,
        "remaining_tokens": context_window - total_reserved_tokens,
    }
