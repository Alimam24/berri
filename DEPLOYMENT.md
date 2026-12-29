# Berri on Windows with Docker Compose

Run these commands in PowerShell from the workspace root. Use Docker Desktop with the WSL 2 Linux backend.

## Configure and start

The root Compose file builds Central from `services/central` and runs it alongside PostgreSQL and the Central worker. The bundled Central source is based on commit `5b6125735e3ee23fbb8cd19f9a7afe93965a579f`. [Upstream Central source](https://github.com/Alimam24/berri/tree/5b6125735e3ee23fbb8cd19f9a7afe93965a579f/berri-central-backend)

If an existing `.env` has `CENTRAL_BACKEND_DIR=./central-source/berri-central-backend`, clear that setting to use the bundled service. Set `CENTRAL_BACKEND_DIR` only when intentionally building from another Central source tree.

Keep an existing `.env` and its PostgreSQL password when restarting an existing volume. For a fresh deployment, generate independent credentials from the template.

```powershell
if (-not (Test-Path -LiteralPath .env)) {
    Get-Content .env.example | ForEach-Object {
        if ($_ -match '^(POSTGRES_PASSWORD|JWT_SECRET|PATH_2_SERVICE_TOKEN)=$') {
            $_ + [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
        } else {
            $_
        }
    } | Set-Content -LiteralPath .env -Encoding ascii
}
```

Use a URL-safe PostgreSQL username and password because Central's SQLAlchemy connection URL is assembled from those settings.

```powershell
docker desktop start
docker info --format '{{.OSType}}'
docker compose up --build -d --wait
docker compose ps
```

Central is available at `http://127.0.0.1:8100` by default. This stack runs without GPU hardware or any Path 2 files. The [Path integration guide](PATH_INTEGRATION.md) covers connecting Path 1 and Path 3.

## Add Path 1 social skills

Set a distinct `PATH_1_SERVICE_TOKEN` in the root `.env`. The override passes it to both Central processes and to Path 1. Set `PATH_1_JEV_API_KEY` locally to enable evaluation of confirmed text. Use synthetic data for development. A missing Jev key leaves text evaluation unavailable, and explicitly skipped answers still score as zero.

- `PATH_1_OLLAMA_URL` defaults to `http://host.docker.internal:11434` on Docker Desktop. Use an Ollama listener the container can reach with `qwen3:4b-instruct-2507-q8_0` installed. If Ollama is another service, use its address as seen from the `paths` network.
- `PATH_1_OLLAMA_MODELS_DIR` points to the host Ollama model directory containing `manifests/` and `blobs/`. Path 1 mounts it read-only and uses the installed tokenizer for prompt budgeting.
- `PATH_1_AUDIO_MODELS_DIR` points to the directory containing `en_US-lessac-medium.onnx`, its `.onnx.json`, and `base.en/`. Provision the files with `python -m scripts.download_audio` from `services/path-1` or point to an existing installation. The container mounts the directory read-only.

From the repository root:

```powershell
docker compose -f docker-compose.yml -f docker-compose.path-1.yml up --build -d --wait
```

Central and its worker use `http://path-1:8001` internally. Only Central publishes a host port. Path 1 runs one process with its durable worker and stores SQLite on the `path1-data` volume. The health check verifies liveness. Generation, grading, and audio additionally depend on the configured providers and models.

### Verify the Path 1 journey

Use a separate project named `berri-p1-it-<name>`, a private disposable env file with fresh credentials and a free loopback `BERRI_CENTRAL_PORT`, and synthetic accounts. The test fixture supplies controlled scoring, story, and audio responses inside the Path 1 container. It also exercises the real SQLite worker, Central's Postgres database, and binary HTTP forwarding.

```powershell
$compose = @('-p', 'berri-p1-it-demo', '--env-file', $isolatedEnv, '-f', 'docker-compose.yml', '-f', 'docker-compose.path-1.yml', '-f', 'services/path-1/tests/fixtures/compose.yml')
docker compose @compose up --build -d --wait
$env:BERRI_PATH1_LIVE_PROJECT = 'berri-p1-it-demo'
$env:BERRI_PATH1_LIVE_URL = 'http://127.0.0.1:8111' # the port in the isolated env file
Push-Location services/central
python -m pytest tests/integration/test_live_path1.py -q
Pop-Location
node mobile/tests/live-path1.mjs
docker compose @compose down --volumes
```

The Node check uses the same API client as the app. It verifies requests and responses through Central. use a device or emulator to verify the screens and microphone controls.

To exercise real Ollama, Piper, and Whisper in that fixture, set `PATH1_TEST_REAL_MODELS=1` before Compose starts and `BERRI_PATH1_LIVE_REAL=1` before running pytest. The fixture still supplies deterministic grades and sends no requests to Jev. Use [the mobile setup](#run-the-mobile-app) to test recording, transcript editing, and resumption on an Android emulator or device.

## Add GPU-enabled Path 2

Use an NVIDIA GPU, the pinned Hugging Face snapshot and the Kaggle `best` checkpoint. Set `PATH_2_SERVICE_TOKEN` in `.env`. Use `PATH_2_MODEL_DIR` and `PATH_2_CHECKPOINT_DIR` to override the default locations. The snapshot must contain `model.safetensors` and its pinned model and processor configuration. The checkpoint must be the step 2000 `best` directory with its manifest, training state, LoRA weights, processor, tokenizer and chat template. Compose mounts both directories read-only. [Docker Desktop GPU requirements](https://docs.docker.com/desktop/features/gpu/)

```powershell
$berriCompose = @('-f', 'docker-compose.yml', '-f', 'docker-compose.path-2.yml')
docker compose @berriCompose up --build -d --wait --wait-timeout 240
docker compose @berriCompose ps
```

The override connects Central and its worker to `http://path-2:8002`. Central seeds the five drawing challenges from `services/path-2/contracts/path-2-challenges.json`. PostgreSQL and Path 2 have no published host ports. To switch this project back to the base stack, run `docker compose @berriCompose down` before starting it with the base file. Compose preserves the PostgreSQL and Path 2 named volumes.

## Run the mobile app

The Expo app is in `mobile/`. Use Node 24.3 or newer in the Node 24 series, a compatible Expo Go client for Expo SDK 58 or a matching development build, and the root Compose stack. Start at the workspace root in PowerShell. Run `npm ci` on first setup or after the lockfile changes. [Expo device setup](https://docs.expo.dev/get-started/set-up-your-environment/)

```powershell
if (Test-Path .mobile-tools/node-v24.24.0-win-x64/node.exe) {
    $env:Path = (Resolve-Path .mobile-tools/node-v24.24.0-win-x64).Path + ';' + $env:Path
}
$berriCompose = @('-f', 'docker-compose.yml', '-f', 'docker-compose.path-2.yml')
docker compose @berriCompose up -d --no-build --wait --wait-timeout 240
Invoke-RestMethod http://127.0.0.1:8100/api/v1/health
Set-Location mobile
npm ci
npm test
```

Choose the setup for your device. Restart Metro after changing `EXPO_PUBLIC_API_URL`. The URL ends at port 8100 because the app appends `/api/v1`.

**Android Studio emulator.** Start the emulator before launching Expo. Android's `10.0.2.2` routes to the Windows loopback address. [Android emulator networking](https://developer.android.com/studio/run/emulator-networking-address)

```powershell
$env:EXPO_PUBLIC_API_URL = 'http://10.0.2.2:8100'
npm run android -- --localhost
```

**Android phone over USB.** Enable USB debugging, connect the device, and approve the device's debugging prompt. Reverse both Central and Metro so the phone uses loopback. [Android Debug Bridge](https://developer.android.com/tools/adb)

```powershell
adb devices
adb reverse tcp:8100 tcp:8100
adb reverse tcp:8081 tcp:8081
$env:EXPO_PUBLIC_API_URL = 'http://127.0.0.1:8100'
npm run android -- --localhost
```

**Phone over Wi-Fi.** Use a trusted private network and synthetic accounts. On Windows, allow inbound TCP 8100 on the chosen private interface for the test phone's IP only, and verify there is no broader inbound rule for that port. From the Compose root, bind Central to that specific Windows LAN address for the test. PostgreSQL and Path 2 stay on Docker networking.

```powershell
# Replace this example with the Windows host's private Wi-Fi address.
$env:BERRI_CENTRAL_BIND_IP = '192.168.1.10'
docker compose @berriCompose up -d --no-deps --no-build central
Set-Location mobile
$env:EXPO_PUBLIC_API_URL = "http://${env:BERRI_CENTRAL_BIND_IP}:8100"
npm start -- --lan
```

Scan the Metro QR code on the phone. After testing, return to the Compose root, set `$env:BERRI_CENTRAL_BIND_IP = '127.0.0.1'`, run `docker compose @berriCompose up -d --no-deps --no-build central`, and remove the temporary firewall rule. On the app, sign in, select or create a child, and open **Problem solving**. **Check result** resumes the existing drawing job if the connection drops.

The host-side integration test uses the production mobile API client, the live CUDA backend, and synthetic accounts. Run it from the Compose root with the default loopback binding.

```powershell
$env:EXPO_PUBLIC_API_URL = 'http://127.0.0.1:8100'
node mobile/tests/live-path2.mjs
.venv\Scripts\python.exe -B -m scripts.inspect_mobile_rasters
```

For production, set `BERRI_ENVIRONMENT=production` and an agreed positive `BERRI_PATH2_RETENTION_DAYS`. Keep the Path network restricted to authorized services. Put HTTPS in front of Central for a network deployment.

## Verify the deployment

```powershell
Invoke-RestMethod http://127.0.0.1:8100/api/v1/health
$berriCompose = @('-f', 'docker-compose.yml', '-f', 'docker-compose.path-2.yml')
docker compose @berriCompose exec -T path-2 python -c "import torch; assert torch.cuda.is_available(); print(torch.cuda.get_device_name(0), torch.version.cuda)"
docker compose @berriCompose logs path-2 | Select-String 'model_loaded'
docker compose @berriCompose exec -T path-2 python -m unittest discover -s tests -v
.venv\Scripts\python.exe -B scripts/validate_compose.py --restart --report reports/compose-central-path2.json
```

The restart test is for a local validation stack. It registers synthetic accounts, submits drawings through Central, interrupts Path 2 while an execution is pending, checks its on-disk job state, starts the service, then checks that the interrupted job completes and that Central can still read the earlier result. It also checks Central's persisted milestone after Central restarts and erases the synthetic child.

Run the parity checks in a temporary container from the same Path 2 image. Stop the serving worker during the test so the two model processes do not compete for the 4 GiB GPU.

```powershell
$archive = (Resolve-Path '../berri_vlm/archived/qwen_kaggle_package').Path
$checkpointOutput = (Resolve-Path '../berri_vlm/results/berri_vlm_qwen_output').Path
$reports = (New-Item -Path reports -ItemType Directory -Force).FullName
docker compose @berriCompose stop path-2
try {
    docker compose @berriCompose run --rm --no-deps -T `
      --volume "${archive}:/kaggle:ro" --volume "${checkpointOutput}:/reference:ro" `
      --volume "${reports}:/reports" --entrypoint python path-2 `
      validate_model.py --data /kaggle/data `
      --training-zip /kaggle/berri_vlm_qwen_training.zip `
      --predictions /reference/validation_predictions_step_2000.csv `
      --report /reports/path2-docker-cuda-validation.json
    if ($LASTEXITCODE -ne 0) { throw 'Docker CUDA parity validation failed' }
} finally {
    docker compose @berriCompose up -d --no-deps --wait --wait-timeout 240 path-2
}
```

## Add Path 3 recommendations

Set `PATH_3_SERVICE_TOKEN` to a distinct service secret in the root `.env`. Central and Path 3 share `RECOMMENDER_TARGET_SCORE` (default 80) and the canonical registry. Set `BERRI_PATH2_SKILL_OBJECTIVE=skill.problem_solving` to publish the approved Path 2 aggregate. Central uses `RECOMMENDATION_COMPLETION_EXCLUSION_DAYS` (default 7).

Before upgrading an existing deployment, back up the Central database. Run these commands from the repo root against the existing Compose project. Keep the backup outside the deployed volume and verify the dump before starting the migration.

```powershell
$backup = Join-Path (Get-Location) ("berri-central-before-path3-" + (Get-Date -Format yyyyMMdd-HHmmss) + ".dump")
docker compose exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /tmp/berri-before-path3.dump'
if ($LASTEXITCODE) { throw 'Central backup failed' }
docker compose exec -T db pg_restore --list /tmp/berri-before-path3.dump
if ($LASTEXITCODE) { throw 'Central backup validation failed' }
docker compose cp db:/tmp/berri-before-path3.dump $backup
if ($LASTEXITCODE) { throw 'Could not copy the Central backup' }
```

Use the existing project name and model settings for the full stack.

```powershell
$stack = @('-f', 'docker-compose.yml', '-f', 'docker-compose.path-1.yml', '-f', 'docker-compose.path-2.yml', '-f', 'docker-compose.path-3.yml')
docker compose @stack up -d --build --wait
docker compose @stack ps
docker compose @stack exec -T path-3 python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8003/health').read().decode())"
```

For a CPU-only development stack with a fresh database, use `docker compose -p berri-path3-dev -f docker-compose.yml -f docker-compose.path-3.yml up -d --build --wait`. Choose an unused `BERRI_CENTRAL_PORT` when running alongside another stack. Path 3 is available only on the Compose `paths` network. See the [Central recommendation API](services/central/docs/RECOMMENDATIONS.md).
