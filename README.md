# Berri Platform

Berri includes an Expo mobile app, the Central API, and separate services for each Path. The default stack runs Central, its worker, and PostgreSQL without a GPU. The drawing service is an optional Docker Compose override.

## Run Central

These commands use PowerShell on Windows with Docker Desktop running in Linux container mode. Start from the project root. For a first run, generate credentials in `.env` from the template. Keep the existing `.env` and database password if you already have a PostgreSQL volume.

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

docker compose up --build -d --wait
Invoke-RestMethod http://127.0.0.1:8100/api/v1/health
```

The health check should report `status: ok` and `database: ok`. Open [Central's API docs](http://127.0.0.1:8100/docs) to try registration and other endpoints in development. Run `docker compose ps` to see the running services. Use `docker compose down` to stop the stack and keep its database volume.

## Add Path 1 social skills

Populate the local Path 1 settings and model paths, then start the Path 1 Compose override. The app uses Central for quizzes, stories, skill reports, and audio. [Path 1 deployment and verification](DEPLOYMENT.md#add-path-1-social-skills).

## Add Path 2 drawing evaluation

You need an NVIDIA GPU, the pinned Qwen model snapshot, and the Kaggle `best` checkpoint. Set `PATH_2_MODEL_DIR`, `PATH_2_CHECKPOINT_DIR`, and `PATH_2_SERVICE_TOKEN` in the root `.env`. The [deployment guide](DEPLOYMENT.md#add-gpu-enabled-path-2) lists the required files.

```powershell
$berriCompose = @('-f', 'docker-compose.yml', '-f', 'docker-compose.path-2.yml')
docker compose @berriCompose up --build -d --wait --wait-timeout 240
docker compose @berriCompose ps
```

Use the same pair of Compose files for logs and shutdown. To switch this project back to Central-only, run `docker compose @berriCompose down`, then use the base startup command above. Both named data volumes are preserved.

## Run the Expo app

With Central running, start an Android Studio emulator. From the project root, run the following with Node.js 24.3 or later in the Node 24 series.

```powershell
Set-Location mobile
npm ci
$env:EXPO_PUBLIC_API_URL = 'http://10.0.2.2:8100'
npm run android -- --localhost
```

The app adds `/api/v1` to `EXPO_PUBLIC_API_URL`. Enable Path 1 for the learner and parent flow or Path 2 for the drawing flow. For a physical device or a custom Central port, see the [mobile deployment instructions](DEPLOYMENT.md#run-the-mobile-app). Run `npm test` from `mobile/` to check the client.

**Account recovery follow-up.** Password reset requires a Central reset flow and email delivery before the app can offer a working “Forgot password?” action.

## Work on a Path

| Location | Role |
| --- | --- |
| [services/central](services/central/README.md) | API for the mobile app and orchestration of the Path services |
| [services/path-1](services/path-1/README.md) | Assessment and story implementation, setup, and acceptance checks |
| [services/path-2](services/path-2/README.md) | Drawing evaluation service, its challenge catalog, and worksheet scenes |
| [services/path-3](services/path-3/README.md) | Recommendation implementation, setup, and acceptance checks |
| [mobile](mobile) | Expo app for Android and iOS |
| [Path service contract](services/central/contracts/path-service.openapi.yaml) | Shared HTTP contract that Path services implement |
| [Path 1 OpenAPI](services/path-1/contracts/path-1.openapi.yaml) | Assessment, story, progress, and audio API |

The [Path integration guide](PATH_INTEGRATION.md) covers connecting services over HTTP, using a team Compose override, and testing against the shared contract.
