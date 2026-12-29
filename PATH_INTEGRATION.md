# Integrate Path 1 and Path 3

Use the [shared Path service OpenAPI contract](services/central/contracts/path-service.openapi.yaml) (v1.0.0). The [Central API](services/central/docs/openapi.json) is the API for the mobile client and is also available at `/docs` in development.

## Run Central without a GPU

Set `POSTGRES_PASSWORD` and `JWT_SECRET` in the root `.env` using [the deployment setup](DEPLOYMENT.md#configure-and-start). Start the base stack from the workspace root.

```powershell
docker compose up --build -d --wait
Invoke-RestMethod http://127.0.0.1:8100/api/v1/health
```

The base stack starts PostgreSQL, Central and its worker. It needs no Path 2 token, model, checkpoint, or GPU. If the drawing stack is running in the same project, stop it as described in the [deployment guide](DEPLOYMENT.md#add-gpu-enabled-path-2) before switching. For a separate local project, set `BERRI_CENTRAL_PORT` to a free port and use a distinct project name with `docker compose -p <name>`.

## Enable the bundled Path 1 service

Use [the Path 1 Compose configuration](DEPLOYMENT.md#add-path-1-social-skills) for the bundled service. Central handles user access and routes quiz, story, report, and audio requests to Path 1 over the private `paths` network. The mobile app uses only the Central API.

## Connect your service

See the [Path 1 setup and handoff](services/path-1/README.md) and its [OpenAPI contract](services/path-1/contracts/path-1.openapi.yaml). The bundled Path 3 service has its [own setup and contract](services/path-3/README.md). Run your service independently during development. For a service listening on the Windows host, set its URL as seen from Docker Desktop, for example `PATH_1_BASE_URL=http://host.docker.internal:8001` or `PATH_3_BASE_URL=http://host.docker.internal:8003`. If your service is in a Compose override on the root stack's `paths` network, use its Compose service name and container port. Use the base URL without a `/v1` suffix.

Set the matching `PATH_1_SERVICE_TOKEN` or `PATH_3_SERVICE_TOKEN` in Central's `.env`, and configure the same value in your service. Give each service a distinct token. Recreate Central and its worker after changing these values.

```powershell
docker compose up -d --wait central worker
```

Central sends the service token as `Authorization: Bearer <token>` and supplies `X-Request-ID` and `X-Correlation-ID`. Verify `GET /health`, authenticated requests, shared error responses and repeatable child erasure with synthetic data. For executions, verify that replaying a request with the same `request_id` returns the same execution. For async work, verify polling through a terminal result. The [live contract tests](services/central/tests/contract) accept `CONTRACT_PATH_1_URL` and `CONTRACT_PATH_1_TOKEN` or their Path 3 equivalents. Run `python -m pytest tests/contract -q` from `services/central` after installing its development requirements.

## Run a team service in Compose

When the team's Dockerfile is ready, an override at the workspace root can build and start it on the `paths` network. This Path 1 example assumes the service listens on port 8001 and reads its token from `BERRI_SERVICE_TOKEN`. Use the variables and port your implementation expects.

```yaml
# docker-compose.path-1.yml
services:
  path-1:
    build: ./services/path-1
    networks: [paths]
    environment:
      BERRI_SERVICE_TOKEN: ${PATH_1_SERVICE_TOKEN:?Set PATH_1_SERVICE_TOKEN in .env}
```

Set `PATH_1_BASE_URL=http://path-1:8001` in the root `.env` and run the base file with the team override. For the bundled recommender, follow the [Path 3 deployment instructions](DEPLOYMENT.md#add-path-3-recommendations).

```powershell
docker compose -f docker-compose.yml -f docker-compose.path-1.yml up --build -d --wait
```
