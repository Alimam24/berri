# Path 1

Path 1 owns assessment and story logic. Put the implementation, its Dockerfile, tests, and `path-1.openapi.yaml` in this directory. Use the [shared Path service contract](../central/contracts/path-service.openapi.yaml) for request envelopes, errors, authentication, and lifecycle events.

## Implement the service

- Implement `GET /health`, execution creation and polling, read-only queries, session events, and child erasure.
- Cover assessment start, answer save, assessment submission, and report lookup. Cover story creation, scene progress, and story answers. The [Central acceptance flow](../central/tests/integration/test_live_central.py) shows the action names and how Central calls them.
- Publish the Path-specific inputs, outputs, and errors in `path-1.openapi.yaml`. Use canonical skill IDs in scored progress and in `path_metadata.skill_id` for approved assessment challenges in [Central's seed catalog](../central/seed/challenges.json). Coordinate IDs with the Path 3 team using the [skill registry requirements](../central/docs/ASSUMPTIONS.md#release-inputs).

## Connect to Central

Start the service on port 8001 for this example. When the service runs directly on Windows, set these values in the root `.env`. Configure your service to accept the same token.

```dotenv
PATH_1_BASE_URL=http://host.docker.internal:8001
PATH_1_SERVICE_TOKEN=<your Path 1 service token>
```

Follow the [root setup](../../README.md#run-central) to start Central without a GPU. If Central is already running, apply the new configuration from the project root.

```powershell
docker compose up -d --wait central worker
```

If you run Path 1 in Compose, use its service name on the `paths` network. See the [Compose example](../../PATH_INTEGRATION.md#run-a-team-service-in-compose).

## Verify the handoff

Run the live contract test against your own development service. From `services/central/`, use Python 3.11 or newer and set the service URL as seen from your test process.

```powershell
python -m pip install -r requirements-dev.txt
$env:CONTRACT_PATH_1_URL = 'http://127.0.0.1:8001'
$env:CONTRACT_PATH_1_TOKEN = '<same Path 1 service token>'
python -m pytest tests/contract -q -k 'test_live_path_service and path_1'
```

Through Central's [API docs](http://127.0.0.1:8100/docs), use a synthetic account and child. Query `skills` through `POST /api/v1/children/{child_id}/paths/path_1/queries`. Create a `path_1` session, submit an assessment or story action, and poll through Central if the response is pending. Verify that replaying the same request ID and payload returns the same execution and that deleting the child clears Path 1 data.
