"""Dataset and Qwen3-VL chat-template collation for Berri drawings."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Any

from PIL import Image
from torch.utils.data import Dataset


ALLOWED_LABELS = ("Correct", "Partially Correct", "Incorrect")
CSV_COLUMNS = ("Sample_ID", "Challenge_ID", "Image_Path", "Solution_Label")


@dataclass(frozen=True)
class DrawingExample:
    sample_id: str
    image_path: Path
    challenge_title: str
    task_instructions: str
    label: str


def _read_challenges(metadata_path: Path) -> dict[str, tuple[str, str]]:
    challenges: dict[str, tuple[str, str]] = {}
    with metadata_path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"Challenge_ID", "Challenge_Title", "Task Summary"}
        if reader.fieldnames is None or not required.issubset(reader.fieldnames):
            raise ValueError(
                f"Challenge metadata must contain {', '.join(sorted(required))}: "
                f"{metadata_path}"
            )
        for line_number, row in enumerate(reader, start=2):
            challenge_id = (row["Challenge_ID"] or "").strip()
            title = (row["Challenge_Title"] or "").strip()
            instructions = (row["Task Summary"] or "").strip()
            if not challenge_id or not title or not instructions:
                raise ValueError(
                    f"Incomplete challenge metadata at {metadata_path}:{line_number}"
                )
            if challenge_id in challenges:
                raise ValueError(f"Duplicate challenge ID in {metadata_path}: {challenge_id}")
            challenges[challenge_id] = (title, instructions)
    if not challenges:
        raise ValueError(f"No challenge metadata found in {metadata_path}")
    return challenges


def _resolve_image_path(
    image_value: str,
    dataset_root: Path,
    image_root: Path,
) -> Path:
    source_path = Path(image_value)
    windows_path = PureWindowsPath(image_value)
    candidates: list[Path] = []

    if source_path.is_absolute():
        candidates.append(source_path)
    elif not windows_path.is_absolute():
        candidates.append(dataset_root / source_path)

    path_parts = windows_path.parts if windows_path.is_absolute() else source_path.parts
    normalized_parts = [part for part in path_parts if part not in ("\\", "/", "")]
    lower_parts = [part.lower() for part in normalized_parts]
    if "images" in lower_parts:
        relative_image = Path(*normalized_parts[lower_parts.index("images") + 1 :])
    else:
        relative_image = Path(*normalized_parts) if normalized_parts else Path(image_value)

    candidates.extend((image_root / relative_image, image_root / Path(image_value).name))
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    tried = ", ".join(str(candidate) for candidate in candidates)
    raise FileNotFoundError(f"Image {image_value!r} was not found; tried: {tried}")


class BerriDrawingDataset(Dataset[DrawingExample]):
    """Reads only sample ID, challenge ID, image path, and the target label."""

    def __init__(
        self,
        csv_path: Path,
        metadata_path: Path,
        dataset_root: Path,
        image_root: Path,
        split_name: str,
    ) -> None:
        self.csv_path = csv_path
        self.dataset_root = dataset_root
        self.image_root = image_root
        challenges = _read_challenges(metadata_path)
        self.examples: list[DrawingExample] = []

        with csv_path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream)
            try:
                header = next(reader)
            except StopIteration as exc:
                raise ValueError(f"{split_name} CSV is empty: {csv_path}") from exc
            if len(header) != len(set(header)):
                raise ValueError(f"{split_name} CSV contains duplicate column names")
            missing = [column for column in CSV_COLUMNS if column not in header]
            if missing:
                raise ValueError(
                    f"{split_name} CSV is missing required columns: {', '.join(missing)}"
                )
            indexes = {column: header.index(column) for column in CSV_COLUMNS}
            seen_sample_ids: set[str] = set()

            for line_number, row in enumerate(reader, start=2):
                if len(row) < len(header):
                    raise ValueError(f"Malformed {split_name} CSV row {line_number}")
                sample_id = row[indexes["Sample_ID"]].strip()
                challenge_id = row[indexes["Challenge_ID"]].strip()
                image_value = row[indexes["Image_Path"]].strip()
                label = row[indexes["Solution_Label"]].strip()
                if not sample_id or not challenge_id or not image_value:
                    raise ValueError(
                        f"Required {split_name} value is empty at CSV row {line_number}"
                    )
                if sample_id in seen_sample_ids:
                    raise ValueError(f"Duplicate {split_name} Sample_ID: {sample_id}")
                if label not in ALLOWED_LABELS:
                    raise ValueError(
                        f"Invalid {split_name} label at CSV row {line_number}: {label!r}"
                    )
                if challenge_id not in challenges:
                    raise ValueError(
                        f"No challenge metadata found for {challenge_id!r} "
                        f"at {csv_path}:{line_number}"
                    )
                seen_sample_ids.add(sample_id)
                title, instructions = challenges[challenge_id]
                self.examples.append(
                    DrawingExample(
                        sample_id=sample_id,
                        image_path=_resolve_image_path(
                            image_value, dataset_root, image_root
                        ),
                        challenge_title=title,
                        task_instructions=instructions,
                        label=label,
                    )
                )

        if not self.examples:
            raise ValueError(f"No {split_name} examples found in {csv_path}")

    def __len__(self) -> int:
        return len(self.examples)

    def __getitem__(self, index: int) -> dict[str, Any]:
        example = self.examples[index]
        with Image.open(example.image_path) as source:
            image = source.convert("RGB")
        return {"example": example, "image": image}


def _messages(item: dict[str, Any], include_target: bool) -> list[dict[str, Any]]:
    example: DrawingExample = item["example"]
    user_text = (
        "Evaluate the drawing using only visible evidence and the challenge instructions. "
        "Return exactly one of these labels and nothing else: Correct, Partially Correct, "
        "Incorrect.\n\n"
        f"Challenge title: {example.challenge_title}\n"
        f"Task instructions: {example.task_instructions}"
    )
    messages: list[dict[str, Any]] = [
        {
            "role": "user",
            "content": [
                {"type": "image", "image": item["image"]},
                {"type": "text", "text": user_text},
            ],
        }
    ]
    if include_target:
        messages.append({"role": "assistant", "content": example.label})
    return messages


class Qwen3VLCollator:
    """Tokenizes full conversations and masks the user/prompt prefix from loss."""

    def __init__(self, processor: Any) -> None:
        self.processor = processor

    def __call__(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        full_messages = [_messages(item, include_target=True) for item in items]
        prompt_messages = [_messages(item, include_target=False) for item in items]
        full = self.processor.apply_chat_template(
            full_messages,
            tokenize=True,
            add_generation_prompt=False,
            return_dict=True,
            return_tensors="pt",
            padding=True,
        )
        prompt = self.processor.apply_chat_template(
            prompt_messages,
            tokenize=True,
            add_generation_prompt=True,
            return_dict=True,
            return_tensors="pt",
            padding=True,
        )
        input_ids = full["input_ids"]
        prompt_ids = prompt["input_ids"]
        prompt_mask = prompt.get("attention_mask")
        full_mask = full.get("attention_mask")
        if prompt_mask is None or full_mask is None:
            raise RuntimeError("The Qwen3-VL processor did not return attention masks")

        labels = input_ids.clone()
        for row_index in range(input_ids.shape[0]):
            prompt_length = int(prompt_mask[row_index].sum().item())
            if not input_ids[row_index, :prompt_length].equal(
                prompt_ids[row_index, :prompt_length]
            ):
                raise RuntimeError(
                    "Prompt token IDs are not a prefix of full-conversation token IDs; "
                    "refusing to train with a misaligned loss mask"
                )
            if prompt_length >= int(full_mask[row_index].sum().item()):
                raise RuntimeError("No assistant completion tokens remain after masking")
            labels[row_index, :prompt_length] = -100
        labels[full_mask == 0] = -100
        if not bool((labels != -100).any(dim=1).all().item()):
            raise RuntimeError("At least one example has no supervised completion tokens")

        batch = dict(full)
        batch["labels"] = labels
        return batch


def build_prompt_messages(item: dict[str, Any]) -> list[dict[str, Any]]:
    """Build the image + challenge-only prompt used for constrained evaluation."""
    return _messages(item, include_target=False)
