# Central v1 integration handoff

The common contract is version 1.0.0. Joint approval and live acceptance remain outstanding. Use synthetic data until all gates below pass.

## Release inputs

- Path 3 must supply `contracts/skill-registry.json` with a version and seven entries in `skills`. Each entry has a canonical lowercase `id`, original string `catalogue_id`, `display_name` and an array of `source_objectives`. Duplicate IDs and ambiguous mappings fail startup. Production requires seven entries. Without a local export, development exposes an empty profile and returns `insufficient_assessment_data`. The catalogue owner must verify semantic mappings and relevance against the actual dataset.
- Replace the empty `seed/challenges.json` list with the approved Path 1 ChallengeCreate objects, each with a matching `path_metadata.skill_id`. Place Path 2's version 1.0.0 export at `contracts/path-2-challenges.json`. Its challenges require unique id and central_id, scene, title, instruction, sort_order and asset_key. The importer assigns the local id to path_metadata.challenge_id. Seeding deactivates obsolete entries for supplied Paths and legacy prototype rows. Review the export against a database copy before deployment.
- Collect path-1.openapi.yaml, path-2.openapi.yaml and path-3.openapi.yaml beside the common contract. These files, released images, credentials, actual catalogue exports, model checkpoints, approved rubric fixtures and scene assets were unavailable in this checkout.
- Configure a separate database or durable /data volume for each image, the documented model mounts, workers, internal port and GPU resources required by its team. Health checks verify liveness only. Check readiness and run authenticated live tests before sending traffic.

## Operations

Start one `python -m app.worker` process alongside the API. It retries pending erasures every 30 seconds, reconciles unfinished jobs with known Path IDs with backoff capped at 300 seconds, retries session notifications with their original IDs and purges completed tombstones after DELETION_RETENTION_DAYS (default seven). Monitor pending tasks and restore previously used services if removed from configuration. Confirm each Path prevents late jobs or requests from recreating erased data.

Use a secret manager, distinct randomly generated service tokens and JWT secret, TLS for network deployments, private service networking and ingress rate limits on registration, login and token refresh. Disable SQL echo, redact proxy logs and limit backup access. Agree retention for results, Path data, backups and logs with the data owner before collecting child data. A Path must return safe messages and summary fields only. Path 1 receives a display name. Other Paths receive an empty profile.

## Mobile owner

From the repository root review `git apply --check berri-central-backend/docs/mobile-v1.patch` and apply it in the mobile integration branch. This proposed patch covers the client API, parent dashboard, removal notice, retry IDs, partial outages and drawing guards. It has not been run on a device.

Before release register the approved illustrations by exact scene ID and test every challenge on the 400 × 300 canvas. Wire lifecycle PATCH on heartbeat, completion and cancellation. Restore pending execution IDs on navigation and poll GET directly. The patch currently resumes via identical input and the original request UUID. Handle expired sessions and changed drafts explicitly, prevent duplicate taps and show a continuing state until terminal. Add deletion-status refresh after 202. Verify token renewal, initial quiz, story, drawing, parent progress, recommendations, service outage and pending deletion on a device. Keep scores in the parent view.

## Live acceptance

Use disposable services only. Set CONTRACT_PATH_1_URL and CONTRACT_PATH_1_TOKEN through CONTRACT_PATH_3_URL and CONTRACT_PATH_3_TOKEN. Run `python -m pytest tests/contract -q`. Set BERRI_LIVE_URL to the Central origin and BERRI_LIVE_FIXTURE to an approved synthetic JSON file. Run `python -m pytest tests/integration/test_live_central.py -q`. The test creates temporary accounts and deletes the synthetic child. Dispose of the stack afterwards.

The fixture keys are skill_id, answers (question ID to synthetic text), story_answer, central_id, strokes, expected_scores (all canonical IDs including nulls) and expected_ranking (ordered pairs of activity ID and score). Derive expectations from the approved rubric and pure recommender. Separately verify restart recovery, provider/model identity, real inference, ranking, offline erasure and UI behavior. Mock test success does not establish these properties.
