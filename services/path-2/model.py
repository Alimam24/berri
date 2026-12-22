import hashlib
import json
import logging
import os
from pathlib import Path
from time import perf_counter

import torch
import yaml
from peft import PeftModel
from peft.tuners.tuners_utils import BaseTunerLayer
from transformers import AutoProcessor, Qwen3VLForConditionalGeneration

from training.dataset import DrawingExample
from training.evaluate import _generate_label, constrained_label_ids


logger = logging.getLogger("uvicorn.error.berri.path_2.model")
ROOT = Path(__file__).resolve().parent
PROCESSOR_FILES = ("processor_config.json", "tokenizer.json", "tokenizer_config.json", "chat_template.jinja")
CHECKPOINT_FILES = ("adapter_config.json", "adapter_model.safetensors") + PROCESSOR_FILES
BEST_CHECKPOINT_STEP = 2000
BEST_ADAPTER_SHA256 = "73377edc38e92fdda65f73c2dfadc2a11eda333fb6bb65b5041adba31f565cf4"
BASE_WEIGHTS_SHA256 = "7de1838c87a5349b016c26a1c3f7d2bc400a3d485f95ef39a7059ffd734977a0"
MIB = 1024**2


def load_checkpoint(checkpoint: Path, config: dict) -> dict:
    state = json.loads((checkpoint / "training_state.json").read_text(encoding="utf-8"))
    manifest = json.loads((checkpoint / "checkpoint_manifest.json").read_text(encoding="utf-8"))["files"]
    compatibility = state["compatibility"]
    for key in ("model_id", "model_revision"):
        if compatibility[key] != config[key]:
            raise ValueError(f"Checkpoint does not match the training {key}")
    for key in ("min_image_pixels", "max_image_pixels", "attention_implementation", "fp16"):
        if compatibility["training"][key] != config[key]:
            raise ValueError(f"Checkpoint does not match the training {key}")
    for name in CHECKPOINT_FILES + ("training_state.json",):
        artifact = checkpoint / name
        with artifact.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != manifest[name]["sha256"]:
            raise ValueError(f"Checkpoint integrity check failed for {name}")
    adapter_config = json.loads((checkpoint / "adapter_config.json").read_text(encoding="utf-8"))
    if adapter_config["base_model_name_or_path"] != config["model_id"] or adapter_config["peft_type"] != "LORA":
        raise ValueError("The checkpoint must be a LoRA adapter for the configured base model")
    for adapter_key, state_key in (("r", "rank"), ("lora_alpha", "alpha"), ("lora_dropout", "dropout")):
        if adapter_config[adapter_key] != compatibility["lora"][state_key]:
            raise ValueError(f"Unexpected LoRA setting {adapter_key}")
    if set(adapter_config["target_modules"]) != set(compatibility["lora"]["target_modules"]):
        raise ValueError("Unexpected LoRA target modules")
    digest = manifest["adapter_model.safetensors"]["sha256"]
    if digest != BEST_ADAPTER_SHA256 or state["global_step"] != BEST_CHECKPOINT_STEP:
        raise ValueError("The configured Kaggle best checkpoint is required")
    return {
        "step": state["global_step"],
        "adapter_sha256": digest,
    }


class DrawingModel:
    def __init__(self, config_path: Path, checkpoint: Path, placement: str = "cuda"):
        started = perf_counter()
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        self.checkpoint = load_checkpoint(checkpoint, config)
        if not torch.cuda.is_available():
            raise RuntimeError("The Kaggle inference pipeline requires a CUDA-enabled PyTorch installation")
        if placement not in {"cuda", "cpu-offload"}:
            raise ValueError("BERRI_PATH2_PLACEMENT must be cuda or cpu-offload")

        self.device = torch.device("cuda:0")
        torch.cuda.init()
        torch.cuda.reset_peak_memory_stats(self.device)
        self.model_id = config["model_id"]
        self.revision = config["model_revision"]
        self.base_source = self.model_id
        source = os.environ.get("BERRI_PATH2_BASE_MODEL")
        if source:
            local = Path(source)
            if local.name != self.revision or not (local / "config.json").is_file():
                raise ValueError(f"BERRI_PATH2_BASE_MODEL must be the full local snapshot for {self.revision}")
            with (local / "model.safetensors").open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != BASE_WEIGHTS_SHA256:
                    raise ValueError("Local base weights do not match the pinned Hugging Face revision")
            self.base_source = str(local)
        self.placement = placement
        self.processor = AutoProcessor.from_pretrained(
            checkpoint, local_files_only=True,
        )
        size = self.processor.image_processor.size
        if (size.shortest_edge, size.longest_edge) != (config["min_image_pixels"], config["max_image_pixels"]):
            raise ValueError("The saved image processor does not match the training pixel bounds")
        self.tokenizer = self.processor.tokenizer
        self.tokenizer.padding_side = "right"
        placement_options = {}
        if placement == "cpu-offload":
            budget = int(os.environ.get("BERRI_PATH2_GPU_MEMORY_MIB", "2400"))
            free, _ = torch.cuda.mem_get_info(self.device)
            if budget <= 0 or budget >= free // MIB:
                raise ValueError("The GPU placement budget must leave free VRAM for inference")
            placement_options = {
                "device_map": "auto",
                "max_memory": {0: f"{budget}MiB", "cpu": "8GiB"},
            }
        base = Qwen3VLForConditionalGeneration.from_pretrained(
            self.base_source, revision=self.revision, dtype=torch.float16, use_safetensors=True,
            attn_implementation=config["attention_implementation"],
            **placement_options,
        )
        if placement == "cuda":
            base.to(self.device)
        elif "disk" in base.hf_device_map.values() or 0 not in base.hf_device_map.values():
            raise RuntimeError("CPU offload must retain CUDA execution and requires enough system RAM to avoid disk offload")
        base.config.use_cache = False
        self.model = PeftModel.from_pretrained(base, checkpoint, is_trainable=False, **placement_options).eval()
        active = self.model.active_adapters
        lora_layers = [layer for layer in self.model.modules() if isinstance(layer, BaseTunerLayer)]
        if active != ["default"] or not lora_layers or any(
            layer.disable_adapters or layer.merged or "default" not in layer.active_adapters
            for layer in lora_layers
        ):
            raise RuntimeError("The trained LoRA adapter is not active and unmerged")
        self.lora_layer_count = len(lora_layers)
        self.candidates = constrained_label_ids(self.tokenizer)
        torch.cuda.synchronize(self.device)
        self.loading_seconds = perf_counter() - started
        self.load_peak_allocated_mib = torch.cuda.max_memory_allocated(self.device) / MIB
        self.load_peak_reserved_mib = torch.cuda.max_memory_reserved(self.device) / MIB
        logger.info("model_loaded model=%s revision=%s step=%d placement=%s lora_layers=%d load_seconds=%.2f peak_mib=%.1f",
                    self.model_id, self.revision, self.checkpoint["step"], self.placement,
                    self.lora_layer_count, self.loading_seconds, self.load_peak_allocated_mib)

    def classify(self, image, challenge_id, title, instructions):
        example = DrawingExample(challenge_id, Path(), title, instructions, "")
        return _generate_label(
            self.model, self.processor, self.tokenizer, {"image": image, "example": example},
            self.device, self.candidates,
        )
