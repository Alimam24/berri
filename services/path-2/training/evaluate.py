"""Validation-only constrained decoding and classification metrics."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import torch

from .dataset import ALLOWED_LABELS, BerriDrawingDataset, build_prompt_messages


def constrained_label_ids(tokenizer: Any) -> dict[tuple[int, ...], str]:
    candidates = {
        tuple(tokenizer.encode(label, add_special_tokens=False)): label
        for label in ALLOWED_LABELS
    }
    if any(not token_ids for token_ids in candidates):
        raise ValueError("A candidate label tokenized to an empty sequence")
    if len(candidates) != len(ALLOWED_LABELS):
        raise ValueError("Candidate labels have ambiguous token sequences")
    return candidates


def _generate_label(
    model: Any,
    processor: Any,
    tokenizer: Any,
    item: dict[str, Any],
    device: torch.device,
    candidate_ids: dict[tuple[int, ...], str],
) -> str:
    inputs = processor.apply_chat_template(
        build_prompt_messages(item),
        tokenize=True,
        add_generation_prompt=True,
        return_dict=True,
        return_tensors="pt",
    )
    inputs = {
        key: value.to(device) if torch.is_tensor(value) else value
        for key, value in inputs.items()
    }
    prompt_length = inputs["input_ids"].shape[1]
    eos_token_id = tokenizer.eos_token_id
    if eos_token_id is None:
        raise ValueError("Tokenizer has no EOS token for constrained candidate decoding")

    def allowed_tokens(_batch_id: int, sequence: torch.Tensor) -> list[int]:
        generated = tuple(sequence[prompt_length:].tolist())
        allowed: set[int] = set()
        for token_ids in candidate_ids:
            if token_ids[: len(generated)] != generated:
                continue
            if len(generated) < len(token_ids):
                allowed.add(token_ids[len(generated)])
            else:
                allowed.add(eos_token_id)
        if not allowed:
            raise RuntimeError(
                f"Constrained decoding reached a disallowed token prefix: {generated}"
            )
        return sorted(allowed)

    with torch.inference_mode(), torch.autocast(
        device_type="cuda", dtype=torch.float16
    ):
        generated = model.generate(
            **inputs,
            max_new_tokens=max(len(token_ids) for token_ids in candidate_ids) + 1,
            prefix_allowed_tokens_fn=allowed_tokens,
            do_sample=False,
            use_cache=True,
        )
    completion = generated[0, prompt_length:]
    decoded = tokenizer.decode(completion, skip_special_tokens=True).strip()
    if decoded not in ALLOWED_LABELS:
        raise RuntimeError(f"Constrained decoder returned an unexpected label: {decoded!r}")
    return decoded


def classification_metrics(
    references: list[str], predictions: list[str]
) -> dict[str, Any]:
    if len(references) != len(predictions) or not references:
        raise ValueError("Validation references and predictions must be non-empty and aligned")
    confusion = [[0 for _ in ALLOWED_LABELS] for _ in ALLOWED_LABELS]
    label_index = {label: index for index, label in enumerate(ALLOWED_LABELS)}
    for reference, prediction in zip(references, predictions):
        if reference not in label_index or prediction not in label_index:
            raise ValueError("Metrics received a label outside the allowed label set")
        confusion[label_index[reference]][label_index[prediction]] += 1

    per_class: dict[str, dict[str, float | int]] = {}
    total = len(references)
    correct = sum(confusion[index][index] for index in range(len(ALLOWED_LABELS)))
    recalls: list[float] = []
    weighted_f1 = 0.0
    f1_values: list[float] = []
    prediction_distribution: dict[str, int] = {}
    for index, label in enumerate(ALLOWED_LABELS):
        true_positive = confusion[index][index]
        support = sum(confusion[index])
        predicted_count = sum(row[index] for row in confusion)
        precision = true_positive / predicted_count if predicted_count else 0.0
        recall = true_positive / support if support else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall
            else 0.0
        )
        per_class[label] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": support,
        }
        recalls.append(recall)
        f1_values.append(f1)
        weighted_f1 += f1 * support
        prediction_distribution[label] = predicted_count

    return {
        "sample_count": total,
        "accuracy": correct / total,
        "macro_f1": sum(f1_values) / len(ALLOWED_LABELS),
        "weighted_f1": weighted_f1 / total,
        "balanced_accuracy": sum(recalls) / len(ALLOWED_LABELS),
        "per_class": per_class,
        "confusion_matrix": {
            "labels": list(ALLOWED_LABELS),
            "rows_reference_columns_prediction": confusion,
        },
        "prediction_distribution": prediction_distribution,
    }


def evaluate_validation(
    model: Any,
    processor: Any,
    dataset: BerriDrawingDataset,
    device: torch.device,
) -> tuple[dict[str, Any], list[str], list[str]]:
    tokenizer = processor.tokenizer
    candidate_ids = constrained_label_ids(tokenizer)
    was_training = model.training
    model.eval()
    references: list[str] = []
    predictions: list[str] = []
    for index in range(len(dataset)):
        item = dataset[index]
        example = item["example"]
        references.append(example.label)
        predictions.append(
            _generate_label(model, processor, tokenizer, item, device, candidate_ids)
        )
    if was_training:
        model.train()
    return classification_metrics(references, predictions), references, predictions


def write_validation_outputs(
    output_dir: Path,
    global_step: int,
    metrics: dict[str, Any],
    dataset: BerriDrawingDataset,
    references: list[str],
    predictions: list[str],
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    metrics_path = output_dir / f"validation_metrics_step_{global_step}.json"
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    predictions_path = output_dir / f"validation_predictions_step_{global_step}.csv"
    with predictions_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("Sample_ID", "Reference_Label", "Predicted_Label"))
        for example, reference, prediction in zip(
            dataset.examples, references, predictions
        ):
            writer.writerow((example.sample_id, reference, prediction))
