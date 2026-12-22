"""Compare the Path 2 model with the archived Kaggle evaluator on local validation images."""

import argparse
import csv
import json
import os
import platform
import tempfile
from collections import Counter
from pathlib import Path
from statistics import mean, median
from time import perf_counter, sleep
from uuid import uuid4
from zipfile import ZipFile

import PIL
import peft
import torch
import transformers
from fastapi.testclient import TestClient
from transformers import AutoProcessor

from app import create_app, load_model
from model import MIB, ROOT
from training.dataset import BerriDrawingDataset, build_prompt_messages
from training.evaluate import classification_metrics, constrained_label_ids, evaluate_validation


def archive_matches(source: Path):
    with ZipFile(source) as archive:
        for name in ("training/config.yaml", "training/dataset.py", "training/evaluate.py"):
            original = archive.read(name).replace(b"\r\n", b"\n")
            local = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
            if name == "training/evaluate.py":
                original = original.replace(b"\nfrom dataset import ", b"\nfrom .dataset import ", 1)
            if original.rstrip() != local.rstrip():
                raise RuntimeError(f"The local reference file differs from the Kaggle archive: {name}")


def preprocess(processor, item):
    return processor.apply_chat_template(
        build_prompt_messages(item), tokenize=True, add_generation_prompt=True,
        return_dict=True, return_tensors="pt",
    )


def http_smoke(model):
    with tempfile.TemporaryDirectory() as scratch:
        os.environ["BERRI_PATH2_DB"] = str(Path(scratch) / "smoke.sqlite3")
        os.environ["BERRI_SERVICE_TOKEN"] = str(uuid4())
        os.environ["BERRI_ENVIRONMENT"] = "test"
        headers = {"Authorization": "Bearer " + os.environ["BERRI_SERVICE_TOKEN"]}
        with TestClient(create_app(lambda: model)) as client:
            ready = client.get("/ready", headers=headers)
            ready.raise_for_status()
            accepted = client.post("/v1/executions", headers=headers, json={
                "request_id": str(uuid4()), "child_id": str(uuid4()), "session_id": str(uuid4()),
                "challenge_id": "p2.PS-101",
                "input": {"action": "submit_drawing", "challenge_id": "PS-101",
                          "strokes": [[[160, 89], [168, 108], [174, 145], [183, 205], [185, 244]]]},
            })
            accepted.raise_for_status()
            if accepted.status_code != 202:
                raise RuntimeError("The actual CUDA submission was not queued")
            deadline = perf_counter() + 120
            while perf_counter() < deadline:
                polled = client.get("/v1/executions/" + accepted.json()["execution_id"], headers=headers)
                polled.raise_for_status()
                execution = polled.json()
                if execution["status"] in {"completed", "failed"}:
                    return execution
                sleep(0.1)
    raise RuntimeError("The actual CUDA submission did not finish before the timeout")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="Kaggle data directory with validation.csv and images")
    parser.add_argument("--training-zip", type=Path, required=True, help="Original berri_vlm_qwen_training.zip")
    parser.add_argument("--predictions", type=Path, required=True, help="Original validation_predictions_step_2000.csv")
    parser.add_argument("--per-stratum", type=int, default=1, help="Samples per challenge and label, or 0 for the full split")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.per_stratum < 0:
        parser.error("--per-stratum must be zero or positive")

    archive_matches(args.training_zip)
    dataset = BerriDrawingDataset(
        args.data / "validation.csv", args.data / "challenge_metadata.csv", args.data, args.data / "images", "validation",
    )
    with (args.data / "validation.csv").open(encoding="utf-8-sig", newline="") as stream:
        challenges = {row["Sample_ID"]: row["Challenge_ID"] for row in csv.DictReader(stream)}
    with args.predictions.open(encoding="utf-8-sig", newline="") as stream:
        kaggle = {row["Sample_ID"]: row for row in csv.DictReader(stream)}

    backend = load_model()
    reference = AutoProcessor.from_pretrained(
        backend.base_source, revision=backend.revision, local_files_only=True,
        min_pixels=3136, max_pixels=401408,
    )
    reference.tokenizer.padding_side = "right"
    if backend.candidates != constrained_label_ids(reference.tokenizer):
        raise RuntimeError("Saved processor and Kaggle base processor disagree on label tokens")

    # Hook a LoRA B projection that resides on CUDA to verify the trained branch executes.
    invocation_count = 0

    def count_active_lora(_module, _inputs, output):
        nonlocal invocation_count
        if output.is_cuda:
            invocation_count += 1

    layer = next(module.lora_B["default"] for module in backend.model.modules()
                 if hasattr(module, "lora_B") and "default" in module.lora_B
                 and module.lora_B["default"].weight.is_cuda)
    hook = layer.register_forward_hook(count_active_lora)
    torch.cuda.reset_peak_memory_stats()
    counts = Counter()
    rows = []
    try:
        for index, example in enumerate(dataset.examples):
            challenge = challenges[example.sample_id]
            stratum = (challenge, example.label)
            if args.per_stratum and counts[stratum] >= args.per_stratum:
                continue
            item = dataset[index]
            original = kaggle[example.sample_id]
            if original["Reference_Label"] != example.label:
                raise RuntimeError(f"Archived label differs for {example.sample_id}")
            with item["image"] as image:
                expected = preprocess(reference, item)
                actual = preprocess(backend.processor, item)
                if expected.keys() != actual.keys() or any(
                    not torch.equal(expected[key], actual[key]) for key in expected
                ):
                    raise RuntimeError(f"Kaggle and backend preprocessing disagree for {example.sample_id}")
                _, _, predictions = evaluate_validation(backend.model, reference, [item], backend.device)
                torch.cuda.synchronize()
                started = perf_counter()
                backend_prediction = backend.classify(image, challenge, example.challenge_title, example.task_instructions)
                torch.cuda.synchronize()
                latency = perf_counter() - started
            counts[stratum] += 1
            rows.append({
                "sample_id": example.sample_id, "challenge_id": challenge, "reference_label": example.label,
                "saved_kaggle_prediction": original["Predicted_Label"], "local_kaggle_prediction": predictions[0],
                "backend_prediction": backend_prediction, "backend_seconds": latency,
            })
            print(json.dumps(rows[-1]), flush=True)
    finally:
        hook.remove()
    if len({row["challenge_id"] for row in rows}) != 5 or not invocation_count:
        raise RuntimeError("Validation did not cover all five challenges with active CUDA LoRA inference")

    peak_allocated = torch.cuda.max_memory_allocated() / MIB
    peak_reserved = torch.cuda.max_memory_reserved() / MIB
    torch.cuda.reset_peak_memory_stats()
    started = perf_counter()
    http_execution = http_smoke(backend)
    http_seconds = perf_counter() - started
    labels = [row["reference_label"] for row in rows]
    latencies = [row["backend_seconds"] for row in rows]
    metrics = {key: classification_metrics(labels, [row[key] for row in rows])
               for key in ("saved_kaggle_prediction", "local_kaggle_prediction", "backend_prediction")}
    report = {
        "python": platform.python_version(),
        "torch": torch.__version__, "cuda": torch.version.cuda, "gpu": torch.cuda.get_device_name(0),
        "compute_capability": torch.cuda.get_device_capability(0),
        "total_vram_mib": torch.cuda.get_device_properties(0).total_memory / MIB,
        "transformers": transformers.__version__, "peft": peft.__version__, "pillow": PIL.__version__,
        "model_id": backend.model_id, "revision": backend.revision, "checkpoint": backend.checkpoint,
        "placement": backend.placement, "device_map": getattr(backend.model, "hf_device_map", {}),
        "lora_layers": backend.lora_layer_count, "cuda_lora_forward_calls": invocation_count,
        "model_load_seconds": backend.loading_seconds,
        "load_peak_allocated_mib": backend.load_peak_allocated_mib,
        "load_peak_reserved_mib": backend.load_peak_reserved_mib,
        "parity_peak_allocated_mib": peak_allocated, "parity_peak_reserved_mib": peak_reserved,
        "backend_seconds": {"minimum": min(latencies), "median": median(latencies),
                            "mean": mean(latencies), "maximum": max(latencies)},
        "local_evaluator_matches": sum(row["local_kaggle_prediction"] == row["backend_prediction"] for row in rows),
        "saved_kaggle_matches": sum(row["saved_kaggle_prediction"] == row["backend_prediction"] for row in rows),
        "preprocessing_tensors_match": len(rows), "sample_count": len(rows),
        "sample_metrics": metrics, "samples": rows,
        "cuda_http_smoke": {"execution": http_execution, "seconds": http_seconds,
                            "peak_allocated_mib": torch.cuda.max_memory_allocated() / MIB,
                            "peak_reserved_mib": torch.cuda.max_memory_reserved() / MIB},
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if http_execution["status"] != "completed" or report["local_evaluator_matches"] != len(rows):
        raise SystemExit("Backend CUDA HTTP or local evaluator parity failed. See the report.")


if __name__ == "__main__":
    main()
