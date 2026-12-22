# Path 3

Path 3 owns ranked activity recommendations. Put the implementation, its Dockerfile, tests, and `path-3.openapi.yaml` in this directory. Use the [shared Path service contract](../central/contracts/path-service.openapi.yaml) for request envelopes, errors, and authentication.

## Implement the service

- Implement `GET /health`, child erasure, and the read-only `recommend_activities` query on `POST /v1/queries`. Central sends measured `skill_scores` and `top_k`. Return the ranked result specified by the shared contract and handle empty scores with `insufficient_assessment_data`.
- Follow the shared contract for unsupported execution, polling, and session-event requests. Publish the Path-specific interface in `path-3.openapi.yaml`.
- Supply the approved `services/central/contracts/skill-registry.json` and coordinate its canonical IDs with Path 1. See the [registry format and release inputs](../central/docs/ASSUMPTIONS.md#release-inputs).

## Connect to Central

Start the service on port 8003 for this example. When the service runs directly on Windows, set these values in the root `.env`. Configure your service to accept the same token.

```dotenv
PATH_3_BASE_URL=http://host.docker.internal:8003
PATH_3_SERVICE_TOKEN=<your Path 3 service token>
```

Follow the [root setup](../../README.md#run-central) to start Central without a GPU. If Central is already running, apply the new configuration from the project root.

```powershell
docker compose up -d --wait central worker
```

If you run Path 3 in Compose, use its service name on the `paths` network. See the [Compose example](../../PATH_INTEGRATION.md#run-a-team-service-in-compose).

## Verify the handoff

Run the live contract test against your own development service. From `services/central/`, use Python 3.11 or newer and set the service URL as seen from your test process.

```powershell
python -m pip install -r requirements-dev.txt
$env:CONTRACT_PATH_3_URL = 'http://127.0.0.1:8003'
$env:CONTRACT_PATH_3_TOKEN = '<same Path 3 service token>'
python -m pytest tests/contract -q -k 'test_live_path_service and path_3'
```

Through Central's [API docs](http://127.0.0.1:8100/docs), call `GET /api/v1/children/{child_id}/recommendations?top_k=5` for a synthetic child. A child without measured scores should receive `insufficient_assessment_data`. To exercise ranking through Central, use the approved registry and a synthetic child with mapped assessment scores, then compare the returned activity IDs and order with the expected ranking.
