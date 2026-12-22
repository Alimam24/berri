# Berri deployment validation

## Deployment

`docker compose up --build -d` built both application images and started Central, PostgreSQL, the Central reconciliation worker, and the real Path 2 service. Central used upstream commit `5b6125735e3ee23fbb8cd19f9a7afe93965a579f` and its existing Dockerfile, entry point, authentication, authorization, and Alembic migrations.

The Windows host ran Docker Engine 29.9.3, Docker Compose 5.7.0, WSL 3.0.5 in WSL 2 mode, and NVIDIA driver 610.91 on a GeForce RTX 3050 Ti Laptop GPU with 4,096 MiB of VRAM. Docker's Linux distribution exposed the GPU device, and a disposable Linux container initialized CUDA and detected one device.

PostgreSQL reached revision `0002`. Live registration, login, refresh-token rotation, and an authenticated catalogue request succeeded. The catalogue returned exactly `p2.PS-101`, `p2.PS-104`, `p2.PS-108`, `p2.PS-111`, and `p2.PS-112`. Central published port 8100 on loopback. The database and Path 2 databases use `berri_central-db` and `berri_path2-data` respectively.

The build needed additional space on C:. I reclaimed 205.7 MB of unused Docker build cache older than one week and ran a filesystem trim on Docker's volume. I also applied reversible NTFS compression to 13 CUDA/PyTorch DLLs in the workspace's existing Windows virtual environment.

## Test results

| Check | Observed result |
| --- | --- |
| CUDA inside Path 2 | `torch.cuda.is_available()` passed, and a real FP16 CUDA tensor operation returned the expected result. Linux used Python 3.11.18, PyTorch 2.14.1+cu130, Transformers 5.20.2, and PEFT 0.21.2. |
| Fine-tuned checkpoint | Path 2 loaded the pinned Qwen revision `89644892e4d85e24eaac8bacfd4f463576704203` and the step 2000 LoRA checkpoint. The evaluator recorded 112 active LoRA layers and 72 calls to the instrumented LoRA projection on CUDA. The deployment uses FP16 CPU offload with a 2,400 MiB GPU placement budget. |
| Path 2 acceptance suite | All 11 tests passed inside the deployed Linux image. |
| Drawing through Central | A synthetic PS-101 drawing went from `accepted` to `processing` to `completed` with `partially_correct`. Replaying the request preserved the execution and its single attempt. A different authenticated guardian received 404 for the child and the execution. |
| Interrupted Path 2 restart | A second drawing was persisted as `processing` when Path 2 was killed. Path 2 resumed it after startup, and it completed as attempt two. The first drawing remained retrievable. |
| Central restart and persistence | Completing PS-101 produced exactly one persisted milestone and advanced the child to PS-104. The milestone and replay output remained retrievable after Central restarted. Coordinated deletion of the synthetic child completed. |
| Docker prediction parity | Preprocessing tensors and predictions matched on all 15 labeled samples across all five challenges. Predictions matched both the rerun Kaggle evaluator and the archived Kaggle predictions. The real model also completed the direct Path 2 HTTP smoke test. |
| Final stack and disk | Central, PostgreSQL, and Path 2 were healthy. The Central worker was running and has no dedicated health endpoint. C: had 56.9 GiB free. PostgreSQL and Path 2 published no host ports. Docker inspection confirmed read-only checkpoint and model mounts and a writable Path 2 data volume. |

Docker parity measured a 106.76 s model load, 1.54 s median inference latency, and 2,410 MiB peak PyTorch reserved CUDA memory. On this 15-sample parity set the model classified 8 samples correctly and scored 0.508 macro F1. These figures describe the selected sample. [Docker CUDA measurements](reports/path2-docker-cuda-validation.json) · [Central and restart results](reports/compose-central-path2.json)

The resume verified the completed test logs, reports, mounts, and current container state. It used the existing images and volumes without running a new build or dependency installation.

## Startup and shutdown

Run from the Path 2 workspace in PowerShell. Use the local `.env` and existing model mounts. [Windows setup](DEPLOYMENT.md)

```powershell
# Start the existing images and wait for readiness
docker compose up -d --no-build --wait --wait-timeout 240

# Initial build or a deployment with source changes
docker compose up --build -d

# Check current status
docker compose ps
Invoke-RestMethod http://127.0.0.1:8100/api/v1/health

# Stop containers while retaining the containers and their data
docker compose stop

# Remove containers and networks while retaining the named volumes
docker compose down
```

## Path 2 mobile acceptance

The Android Expo bundle exported with all five worksheets. Each bundled PNG is byte-identical to the corresponding Path 2 worksheet. The drawing surface displays the entire 4:3 image and records black strokes in a 400 × 300 coordinate space. The app sends strokes and matching challenge IDs to Central. Path 2 composites the 800 × 600 RGB PNG and applies the existing model processor. Completed example drawings and the evaluator rubric are excluded from the app.

The mobile JavaScript client ran against the live Compose stack from Node. It exercised guardian login, authorization refresh after a rejected test access token, child selection, the Path 2 catalogue, submission, polling, results, and progress through all five challenges with Path 1 unconfigured. For PS-101, the test dropped the first Central response and reopened the client. The same request ID, Central execution ID, and single attempt were preserved. All five completed steps were recorded, and the synthetic child was deleted through Central.

The PNGs below were captured from the actual Path 2 queue before inference finished. Each matched a fresh render using the bundled worksheet and the submitted stroke coordinates pixel for pixel. The fixture is a synthetic stroke for transport validation. The recorded model labels do not estimate classification accuracy. [Live client results](reports/mobile-path2/live-results.json) · [Raster checks](reports/mobile-path2/raster-checks.json) · [Captured PNG contact sheet](reports/mobile-path2/queued-pngs.png)

| Challenge | Worksheet in Android bundle | Queued PNG and Central ID | Real CUDA result | Persisted progress | Native UI |
| --- | --- | --- | --- | --- | --- |
| PS-101 · Well | Exact match | Captured, pixel match · `p2.PS-101` | `partially_correct`, one try after replay | 1/5 → PS-104 | Pending |
| PS-104 · Sheep pen | Exact match | Captured, pixel match · `p2.PS-104` | `incorrect`, one try | 2/5 → PS-108 | Pending |
| PS-108 · Car and rocks | Exact match | Captured, pixel match · `p2.PS-108` | `incorrect`, one try | 3/5 → PS-111 | Pending |
| PS-111 · River | Exact match | Captured, pixel match · `p2.PS-111` | `partially_correct`, one try | 4/5 → PS-112 | Pending |
| PS-112 · Apple | Exact match | Captured, pixel match · `p2.PS-112` | `incorrect`, one try | 5/5 · Finished | Pending |

The seven automated regressions cover worksheet identity, coordinate scaling and validation, duplicate taps, lost POST responses, bounded polling and GET-only recovery, session expiry, and unsupported results. The frontend lockfile aligns React and React DOM and pins the existing Expo version. The Docker services and model were reused for all mobile tests.

### Mobile files

- `mobile/assets/worksheets/PS-101.png`, `PS-104.png`, `PS-108.png`, `PS-111.png`, and `PS-112.png`
- `mobile/src/problem/scenes.js`, `DrawingCanvas.js`, `strokes.js`, `FlowParts.js`, and `execution.js`
- `mobile/app/problem/[childId]/index.js`, `mobile/app/problem/[childId]/progress.js`, and `mobile/app/child/[childId]/index.js`
- `mobile/src/api.js`, `mobile/src/auth.js`, and `mobile/src/storage.js`
- `mobile/package.json`, `mobile/package-lock.json`, and `mobile/.env.example`
- `mobile/tests/path2.test.mjs` and `mobile/tests/live-path2.mjs`
- Workspace files `scripts/inspect_mobile_rasters.py`, `docker-compose.yml`, `.env.example`, `.gitignore`, `.dockerignore`, `DEPLOYMENT.md`, and `DEPLOYMENT_VALIDATION.md`

## Remaining integration discrepancies and limits

- Central's upstream `/api/v1/paths` status checks Path liveness. The Compose health check separately uses Path 2's authenticated model readiness endpoint.
- Android Debug Bridge found no attached device, and Expo could not find an Android emulator. Native worksheet display, touch capture, screen transitions, and connectivity on an emulator or phone remain unverified. [Windows mobile setup](DEPLOYMENT.md#run-the-mobile-app)
- Windows host connectivity was verified against Central's default loopback binding. The optional LAN binding remains opt-in and was not enabled for the test.
- This deployment contains Central and the real Path 2 service. Path 1 and Path 3 remain outside this mobile validation.
