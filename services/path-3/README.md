# Path 3 activity recommendations

Path 3 is a stateless, CPU-only service. It loads the three active catalogue CSVs, validates the 100 activity IDs, seven skill IDs and 311 mappings, and ranks using the existing relevance-weighted ranker. The packaged CSVs preserve instructions, safety and source metadata. The standalone prototype and its SQLite archive stay in the source project.

## Service contract

- `GET /health` confirms startup and catalogue loading.
- `POST /v1/queries` supports `recommend_activities`. Send a bearer token, UUID trace headers and the standard query envelope. The only supported `child_profile` field is optional `age_years`, an integer from 1 to 17 or null. Central sends age in completed years.
- Query params carry `skill_scores` (measured scores 0–100 by canonical ID), `top_k` (1–20, default 5), and optional `excluded_activity_ids` (catalogue ACT IDs).
- Results include positive-gap skills, unrounded relevance scores and activity details. Empty statuses cover insufficient assessments, all measured scores at target, missing age, and no eligible positive-score activities.
- `DELETE /v1/children/{child_id}` returns 204 idempotently. Execution submission returns 422, execution polling returns 404, and session events receive a 202 acknowledgement.

See the [Path 3 OpenAPI contract](contracts/path-3.openapi.yaml) and [shared Path contract](../central/contracts/path-service.openapi.yaml).

## Configuration

Set `BERRI_SERVICE_TOKEN` to Central's Path 3 token. Set `SKILL_REGISTRY_FILE` to the canonical registry location when running outside this repo layout. Use the same `RECOMMENDER_TARGET_SCORE` on both services (80 by default). For standalone development, run from this directory after installing `requirements.txt`.

```powershell
$env:BERRI_SERVICE_TOKEN = 'local-path-3-token'
python -m uvicorn app:app --port 8003
```

Run the catalogue, ranking and contract tests with `python -m pip install -r requirements-dev.txt` followed by `python -m pytest -q`.

See the [deployment guide](../../DEPLOYMENT.md#add-path-3-recommendations) for Compose and backups.
