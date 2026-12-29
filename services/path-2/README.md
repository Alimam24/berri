# Berri Path 2

For the unified Central, PostgreSQL and GPU-enabled Path 2 deployment, see [Docker Compose on Windows](../../DEPLOYMENT.md).

FastAPI service for the five Qwen drawing challenges. It loads the Kaggle step 2000 `best` LoRA checkpoint with PEFT and reuses the Kaggle prompt and constrained decoder. It validates the adapter weights, processor, tokenizer, chat template and training state against the checkpoint manifest.

- Base model `Qwen/Qwen3-VL-2B-Instruct` at revision `89644892e4d85e24eaac8bacfd4f463576704203`.
- Adapter SHA-256 `73377edc38e92fdda65f73c2dfadc2a11eda333fb6bb65b5041adba31f565cf4`.
- Required files in `best` are `adapter_model.safetensors`, `adapter_config.json`, `training_state.json`, `checkpoint_manifest.json`, `processor_config.json`, `tokenizer.json`, `tokenizer_config.json` and `chat_template.jinja`.
- FP16 base weights, CUDA FP16 autocast, SDPA attention, RGB preprocessing with 3,136–401,408 pixels and three constrained labels. The deployed renderer composites strokes on the supplied scene before the saved image processor resizes the image.

## Run on Windows

Use Python 3.11 and an NVIDIA driver compatible with the CUDA 13.0 PyTorch wheel. Start from the workspace root. If the snapshot is already present, use its existing path in `BERRI_PATH2_BASE_MODEL`.

```powershell
if (-not (Test-Path .venv/Scripts/python.exe)) { python3.11 -m venv .venv }
.venv\Scripts\python -m pip install --index-url https://download.pytorch.org/whl/cu130 torch==2.14.1 torchvision==0.29.1
.venv\Scripts\python -m pip install -r services/path-2/requirements.txt

$revision = '89644892e4d85e24eaac8bacfd4f463576704203'
$snapshot = ".models/$revision"
.venv\Scripts\hf download Qwen/Qwen3-VL-2B-Instruct --revision $revision --local-dir $snapshot
$env:BERRI_PATH2_BASE_MODEL = (Resolve-Path $snapshot).Path
$env:BERRI_PATH2_CHECKPOINT = (Resolve-Path '../berri_vlm/results/berri_vlm_qwen_output/best').Path
$env:BERRI_ENVIRONMENT = 'development'
$env:BERRI_SERVICE_TOKEN = '<same value as PATH_2_SERVICE_TOKEN in Central>'
$env:BERRI_PATH2_PLACEMENT = 'cpu-offload'
$env:BERRI_PATH2_GPU_MEMORY_MIB = '2400'
.venv\Scripts\python -m uvicorn app:app --app-dir services/path-2 --host 127.0.0.1 --port 8002 --workers 1 --no-access-log
```

For a GPU with sufficient dedicated memory, set `BERRI_PATH2_PLACEMENT=cuda`. The explicit `cpu-offload` setting uses Transformers and Accelerate to keep a portion of the FP16 weights in system RAM and stage them for CUDA inference. The same PEFT adapter, processor and decoding configuration apply in both placements.

The service and inference worker share one process, with one model loaded at startup. Start one Uvicorn process per database. SQLite uses an exclusive process lock, automatically migrates the original schema and requeues work interrupted during processing. Point `BERRI_PATH2_DB` to a persistent database directory writable only by the service account.

`GET /health` reports liveness. Use authenticated `GET /ready` to check CUDA model, scene, worker and database availability. An unavailable model yields HTTP 503 for new drawing submissions. Terminal execution results remain readable. Development serves `/docs` and `/openapi.json`.

## Run on Linux or in Docker

On Linux, use `.venv/bin/python` and `.venv/bin/hf` from the workspace root for installation. Export the checkpoint, optional local snapshot, service token and placement, then start `.venv/bin/python -m uvicorn app:app --app-dir services/path-2 --host 127.0.0.1 --port 8002 --workers 1 --no-access-log`.

On a Docker host with NVIDIA GPU support, mount the original checkpoint and, optionally, a downloaded base snapshot read-only. If `BERRI_PATH2_BASE_MODEL` is omitted, the model loader uses Hugging Face with the pinned revision and the container caches it under `/data/huggingface`.

```sh
docker build -t berri-path2 services/path-2
docker volume create berri-path2-data
export BERRI_SERVICE_TOKEN='<same value as PATH_2_SERVICE_TOKEN in Central>'
docker run --rm --gpus all -p 127.0.0.1:8002:8002 -e BERRI_SERVICE_TOKEN \
  -e BERRI_PATH2_CHECKPOINT=/checkpoint \
  --mount "type=bind,source=$(realpath /path/to/berri_vlm_qwen_output/best),target=/checkpoint,readonly" \
  -v berri-path2-data:/data berri-path2
```

In production, set `BERRI_ENVIRONMENT=production`, issue a unique random service token and set `BERRI_PATH2_RETENTION_DAYS` to the agreed duration. The worker deletes inactive child state after that many days without execution updates, including terminal replay records and drawing previews. Children with queued or processing work are excluded. Development defaults to `0`, which disables automatic expiration. Apply the same retention policy to backups. Restrict network access to Central and authorized operators, and use HTTPS for network deployments. Production disables interactive API documentation.

## Send a drawing

Send strokes in the mobile canvas's 400 × 300 coordinate system. Each stroke contains `[x,y]` points. Path 2 composites the strokes over the matching bundled worksheet scene. The JSON request limit is 1 MiB. The first challenge for a fresh child is `PS-101`. To evaluate another challenge through Central, use the ID returned by the `current` query after progressing through the earlier challenges.

```powershell
$headers = @{Authorization = "Bearer $env:BERRI_SERVICE_TOKEN"}
$child = [guid]::NewGuid().ToString()
$session = [guid]::NewGuid().ToString()
$stroke = @( @(160, 89), @(168, 108), @(174, 145), @(183, 205), @(185, 244) )
$body = @{
    request_id = [guid]::NewGuid().ToString()
    child_id = $child
    session_id = $session
    challenge_id = 'p2.PS-101'
    input = @{
        action = 'submit_drawing'
        challenge_id = 'PS-101'
        strokes = @(,$stroke)
    }
    metadata = @{}
} | ConvertTo-Json -Depth 10 -Compress
$job = Invoke-RestMethod -Method Post 'http://localhost:8002/v1/executions' -Headers $headers -ContentType 'application/json' -Body $body
do {
    Start-Sleep -Seconds 1
    $job = Invoke-RestMethod "http://localhost:8002/v1/executions/$($job.execution_id)" -Headers $headers
} while ($job.status -in @('accepted', 'processing'))
$job | ConvertTo-Json -Depth 10
```

`result.output.outcome` is `correct`, `partially_correct` or `incorrect`. Submit `complete_challenge` with a new `request_id` to continue. Use the same `request_id` and payload for retries. Submissions are processed by one model worker and their results survive service restarts. A queued image is removed from the database when evaluation finishes. `DELETE /v1/children/{child_id}` deletes Path 2 records for that child.

To replay a completed challenge, send `submit_drawing` with `replay: true` inside `input`. The drawing is evaluated normally. Finishing a replay requires no `complete_challenge` request. The `progress` query returns the best outcome and its drawing for each completed level. Replays leave completion, level unlocks, and the original skill assessment unchanged.

## Connect Berri

Configure `PATH_2_BASE_URL` to the service URL as seen from Central, and match `PATH_2_SERVICE_TOKEN` to `BERRI_SERVICE_TOKEN`. The service supports `submit_drawing`, `complete_challenge`, `current`, `progress`, polling, session acknowledgements and child erasure. The metric `metric.problem_solving.challenge_completion` reports catalog completion as a percentage from 0 to 100.

### Problem Solving rubric

Rubric version `1.0` is a project-defined measure of performance on the five Path 2 drawing challenges. It has no psychological validation. Each completed challenge contributes its last successfully evaluated attempt. Correct contributes `1.0`, Partially Correct `0.5`, and Incorrect `0.0`. After the fifth completion, the score is `100 × (correct_count + 0.5 × partially_correct_count) / completed_challenges`. Until there are five completions with usable evidence, Path 2 sends only the existing completion metric.

Path 2 adds the skill observation to the final completion execution. Central stores it in `progress_records`. The details contain outcome counts, challenge coverage, total stars, and scalar fields such as `challenge.PS-101.outcome` and `challenge.PS-101.stars`. Stars follow the existing 1/2/3 display mapping and are descriptive metadata. Replaying a completion returns the original result, including after a restart.

The [canonical registry](../central/contracts/skill-registry.json) maps the five-challenge aggregate to `skill.problem_solving`. Set `BERRI_PATH2_SKILL_OBJECTIVE=skill.problem_solving` before a child's fifth completion to publish that assessment. Compose mounts the registry for Path 2. A standalone service can point `BERRI_PATH2_SKILL_REGISTRY_FILE` at the same file. Path 2 checks that the configured objective appears exactly once. Earlier completions remain available, and children without a published aggregate have an unassessed problem-solving skill in Central.

The root Compose stack seeds Central from `contracts/path-2-challenges.json`. Use the same catalog to map each mobile scene to its PNG in `scenes/`. Those five PNGs are extracted from the original worksheets, fitted to 800 × 600 with white padding and no cropping. Display each full PNG in the 400 × 300 drawing canvas so its coordinates match the renderer. Use the worksheet PNGs as supplied, or set `BERRI_PATH2_SCENES` to a matching version. The versioned API description is `contracts/path-2.openapi.yaml`.

## Verify the backend and Kaggle parity

```powershell
$kaggle = (Resolve-Path '../berri_vlm/archived/qwen_kaggle_package').Path
$output = (Resolve-Path '../berri_vlm/results/berri_vlm_qwen_output').Path
Set-Location services/path-2
..\..\.venv\Scripts\python -m unittest discover -s tests -v
..\..\.venv\Scripts\python validate_model.py --data "$kaggle/data" `
  --training-zip "$kaggle/berri_vlm_qwen_training.zip" `
  --predictions "$output/validation_predictions_step_2000.csv" `
  --report ../../reports/path2-cuda-validation.json
```

The HTTP contract tests use synthetic strokes and a deterministic classifier. The CUDA test uses the original labeled validation PNGs locally, with one sample per available challenge and label by default. Use `--per-stratum 0` to run all 1,485 validation images. The test compares preprocessing tensors, reruns the original evaluator, checks the archived Kaggle predictions on those same inputs, measures CUDA memory and latency, verifies an active LoRA projection executes on CUDA, and exercises a real synthetic drawing through the HTTP worker.
